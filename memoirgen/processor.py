import json
import uuid
from typing import List, Tuple, Dict, Optional
from datetime import datetime, timedelta
from collections import defaultdict

from .models import (
    TravelDay, Checkin, PhotoNote, Expense, Favorite, HandwrittenNote,
    Location, MergedSegment, SensitiveMaterial, ProcessResult,
    PrivacyLevel, MaterialType, MaterialTypeStats
)


HANGZHOU_LOCATION_ALIASES: Dict[str, List[str]] = {
    "西湖": ["西子湖", "West Lake", "西湖风景区"],
    "断桥残雪": ["断桥", "白堤断桥"],
    "苏堤": ["苏堤春晓", "苏公堤"],
    "雷峰塔": ["雷峰夕照", "黄妃塔"],
    "灵隐寺": ["云林寺", "灵隐"],
    "河坊街": ["清河坊", "河坊古街"],
    "南宋御街": ["中山中路", "御街"],
    "龙井茶山": ["龙井村", "龙井茶园"],
    "宋城": ["宋城景区", "杭州宋城"],
    "西溪湿地": ["西溪国家湿地公园"],
    "武林广场": ["武林商圈"],
    "湖滨银泰": ["湖滨in77", "湖滨步行街"],
    "浙江大学": ["浙大", "紫金港校区"],
    "京杭大运河": ["大运河", "运河"],
}


class TravelDataProcessor:
    def __init__(self, travel_day: TravelDay):
        self.travel_day = travel_day
        self.warnings: List[str] = []
        self.corrections: List[str] = []
        self.sensitive_materials: List[SensitiveMaterial] = []
        self._build_location_index()

    def _build_location_index(self):
        self.location_index: Dict[str, str] = {}
        for loc in self.travel_day.known_locations:
            self.location_index[loc.name.lower()] = loc.name
            for alias in loc.aliases:
                self.location_index[alias.lower()] = loc.name
        for canonical, aliases in HANGZHOU_LOCATION_ALIASES.items():
            self.location_index[canonical.lower()] = canonical
            for alias in aliases:
                self.location_index[alias.lower()] = canonical

    def _normalize_location(self, location_name: str) -> str:
        if not location_name:
            return location_name
        normalized = self.location_index.get(location_name.strip().lower())
        if normalized and normalized != location_name:
            self.corrections.append(f"地点别名已标准化: '{location_name}' -> '{normalized}'")
            return normalized
        return location_name

    def process(self) -> ProcessResult:
        self._assign_material_ids()

        original_type_counts = self._count_materials_by_type()

        self._normalize_locations()
        self._validate_and_correct_times()
        self._filter_sensitive_materials()
        duplicate_photos = self._detect_duplicate_photos()
        self._merge_duplicate_photos(duplicate_photos)
        segments = self._merge_by_timeline_and_location()
        segments = self._generate_segment_metadata(segments)

        used_type_counts = self._count_used_materials_by_type(segments)
        used = self._count_used_materials(segments)
        total = sum(original_type_counts.values())

        if used > total:
            used = total

        self.warnings = list(dict.fromkeys(self.warnings))
        self.corrections = list(dict.fromkeys(self.corrections))

        type_stats = {}
        for mtype in MaterialType:
            orig = original_type_counts.get(mtype, 0)
            used_count = used_type_counts.get(mtype, 0)
            sens_count = len([
                sm for sm in self.sensitive_materials
                if sm.material_type == mtype
            ])
            type_stats[mtype] = MaterialTypeStats(
                material_type=mtype,
                total=orig,
                used=used_count,
                sensitive=sens_count
            )

        return ProcessResult(
            segments=segments,
            sensitive_materials=self.sensitive_materials,
            total_materials=total,
            used_materials=used,
            type_stats=type_stats,
            warnings=self.warnings,
            corrections=self.corrections
        )

    def _count_materials_by_type(self) -> Dict[MaterialType, int]:
        return {
            MaterialType.CHECKIN: len(self.travel_day.checkins),
            MaterialType.PHOTO: len(self.travel_day.photos),
            MaterialType.EXPENSE: len(self.travel_day.expenses),
            MaterialType.FAVORITE: len(self.travel_day.favorites),
            MaterialType.HANDWRITTEN: len(self.travel_day.handwritten),
        }

    def _count_used_materials_by_type(self, segments: List[MergedSegment]) -> Dict[MaterialType, int]:
        counts = {mtype: 0 for mtype in MaterialType}
        for seg in segments:
            counts[MaterialType.CHECKIN] += len(seg.checkins)
            counts[MaterialType.PHOTO] += len(seg.photos)
            counts[MaterialType.EXPENSE] += len(seg.expenses)
            counts[MaterialType.FAVORITE] += len(seg.favorites)
            counts[MaterialType.HANDWRITTEN] += len(seg.handwritten)
        return counts

    def _assign_material_ids(self):
        for i, c in enumerate(self.travel_day.checkins):
            if not c.material_id:
                c.material_id = f"checkin_{i+1}"
        for i, p in enumerate(self.travel_day.photos):
            if not p.material_id:
                p.material_id = f"photo_{i+1}"
        for i, e in enumerate(self.travel_day.expenses):
            if not e.material_id:
                e.material_id = f"expense_{i+1}"
        for i, f in enumerate(self.travel_day.favorites):
            if not f.material_id:
                f.material_id = f"favorite_{i+1}"
        for i, h in enumerate(self.travel_day.handwritten):
            if not h.material_id:
                h.material_id = f"handwritten_{i+1}"

    def _normalize_locations(self):
        for c in self.travel_day.checkins:
            c.location = self._normalize_location(c.location)
        for p in self.travel_day.photos:
            if p.location:
                p.location = self._normalize_location(p.location)
        for e in self.travel_day.expenses:
            if e.location:
                e.location = self._normalize_location(e.location)
        for f in self.travel_day.favorites:
            f.location = self._normalize_location(f.location)
        for h in self.travel_day.handwritten:
            if h.location:
                h.location = self._normalize_location(h.location)

    def _validate_and_correct_times(self):
        all_times = []
        for c in self.travel_day.checkins:
            if c.start_time:
                all_times.append((c.get_start_dt(), c, "start"))
            if c.end_time:
                all_times.append((c.get_end_dt(), c, "end"))

        all_times = [(t, obj, tag) for t, obj, tag in all_times if t is not None]
        all_times.sort(key=lambda x: x[0])

        if not all_times:
            self.warnings.append("当前未找到任何有效时间信息，时间线将无法准确排列")
            return

        min_time = all_times[0][0]
        max_time = all_times[-1][0]
        delta = max_time - min_time

        if delta > timedelta(hours=24):
            self.warnings.append(
                f"检测到跨天行程（时间跨度约 {delta.days} 天），请确认是否为同一天的记录。"
                f" 已按时间顺序保留。"
            )

        day_date = None
        try:
            day_date = datetime.strptime(self.travel_day.date, "%Y-%m-%d").date()
        except ValueError:
            try:
                day_date = datetime.strptime(self.travel_day.date, "%Y/%m/%d").date()
            except ValueError:
                self.warnings.append(f"日期格式无法解析: {self.travel_day.date}")

        for c in self.travel_day.checkins:
            if not c.start_time and not c.end_time:
                self.warnings.append(f"打卡点 '{c.location}' 缺少时间信息，将尝试根据上下文推断")

            if c.start_time and c.end_time:
                start = c.get_start_dt()
                end = c.get_end_dt()
                if start and end and end < start:
                    self.corrections.append(
                        f"打卡点 '{c.location}' 结束时间早于开始时间，已自动交换"
                    )
                    c.start_time, c.end_time = c.end_time, c.start_time

            if day_date and c.start_time:
                dt = c.get_start_dt()
                if dt and dt.date() != day_date:
                    self.corrections.append(
                        f"打卡点 '{c.location}' 时间日期与行程日期不符，已校正为 {day_date}"
                    )
                    new_dt = dt.replace(year=day_date.year, month=day_date.month, day=day_date.day)
                    if " " in c.start_time:
                        c.start_time = new_dt.strftime("%Y-%m-%d %H:%M")
                    else:
                        c.start_time = new_dt.strftime("%H:%M")

    def _is_private_or_sensitive(self, privacy: PrivacyLevel) -> bool:
        return privacy in (PrivacyLevel.PRIVATE, PrivacyLevel.SENSITIVE)

    def _filter_sensitive_materials(self):
        filtered_checkins = []
        for c in self.travel_day.checkins:
            if self._is_private_or_sensitive(c.privacy):
                self.sensitive_materials.append(SensitiveMaterial(
                    material_type=MaterialType.CHECKIN,
                    material_id=c.material_id,
                    reason=f"隐私级别: {c.privacy.value}",
                    description=f"私密打卡点: {c.location}"
                ))
            else:
                filtered_checkins.append(c)
        self.travel_day.checkins = filtered_checkins

        filtered_photos = []
        for p in self.travel_day.photos:
            if self._is_private_or_sensitive(p.privacy):
                self.sensitive_materials.append(SensitiveMaterial(
                    material_type=MaterialType.PHOTO,
                    material_id=p.material_id,
                    reason=f"隐私级别: {p.privacy.value}",
                    description=f"私密照片: {p.note[:30] if p.note else p.photo_id}"
                ))
            else:
                filtered_photos.append(p)
        self.travel_day.photos = filtered_photos

        filtered_expenses = []
        for e in self.travel_day.expenses:
            if self._is_private_or_sensitive(e.privacy):
                self.sensitive_materials.append(SensitiveMaterial(
                    material_type=MaterialType.EXPENSE,
                    material_id=e.material_id,
                    reason=f"隐私级别: {e.privacy.value}",
                    description=f"私密消费: ¥{e.amount} ({e.category or '未分类'})"
                ))
            else:
                filtered_expenses.append(e)
        self.travel_day.expenses = filtered_expenses

        filtered_favorites = []
        for f in self.travel_day.favorites:
            if self._is_private_or_sensitive(f.privacy):
                self.sensitive_materials.append(SensitiveMaterial(
                    material_type=MaterialType.FAVORITE,
                    material_id=f.material_id,
                    reason=f"隐私级别: {f.privacy.value}",
                    description=f"私密收藏: {f.location}"
                ))
            else:
                filtered_favorites.append(f)
        self.travel_day.favorites = filtered_favorites

        filtered_handwritten = []
        for h in self.travel_day.handwritten:
            if self._is_private_or_sensitive(h.privacy):
                self.sensitive_materials.append(SensitiveMaterial(
                    material_type=MaterialType.HANDWRITTEN,
                    material_id=h.material_id,
                    reason=f"隐私级别: {h.privacy.value}",
                    description=f"私密手记片段: {h.content[:30]}..."
                ))
            else:
                filtered_handwritten.append(h)
        self.travel_day.handwritten = filtered_handwritten

    def _detect_duplicate_photos(self) -> Dict[str, List[PhotoNote]]:
        note_groups: Dict[str, List[PhotoNote]] = defaultdict(list)
        for p in self.travel_day.photos:
            key = p.note.strip().lower() if p.note else p.photo_id
            if key:
                note_groups[key].append(p)
        return {k: v for k, v in note_groups.items() if len(v) > 1}

    def _merge_duplicate_photos(self, duplicates: Dict[str, List[PhotoNote]]):
        for note, photos in duplicates.items():
            if len(photos) > 1:
                self.corrections.append(
                    f"检测到重复照片备注: '{note[:30]}'（{len(photos)}张），已合并"
                )
                primary = photos[0]
                for dup in photos[1:]:
                    self.sensitive_materials.append(SensitiveMaterial(
                        material_type=MaterialType.PHOTO,
                        material_id=dup.material_id,
                        reason="重复照片备注，已合并",
                        description=f"重复照片已合并至: {primary.material_id} - {dup.note[:30]}"
                    ))
                    self.travel_day.photos.remove(dup)

    def _get_all_timed_items(self):
        items = []
        for c in self.travel_day.checkins:
            dt = c.get_start_dt()
            if dt:
                items.append((dt, "checkin", c))
        for p in self.travel_day.photos:
            dt = p.get_time_dt()
            if dt:
                items.append((dt, "photo", p))
        for e in self.travel_day.expenses:
            dt = e.get_time_dt()
            if dt:
                items.append((dt, "expense", e))
        for f in self.travel_day.favorites:
            dt = f.get_time_dt()
            if dt:
                items.append((dt, "favorite", f))
        for h in self.travel_day.handwritten:
            dt = h.get_time_dt()
            if dt:
                items.append((dt, "handwritten", h))
        items.sort(key=lambda x: x[0])
        return items

    def _find_checkin_for_time(self, items_time: datetime, checkins: List[Checkin]) -> Optional[Checkin]:
        for c in checkins:
            start = c.get_start_dt()
            end = c.get_end_dt()
            if start and end and start <= items_time <= end:
                return c
            if start and abs((items_time - start).total_seconds()) < 3600:
                return c
        return None

    def _find_checkin_by_location(self, location: str, checkins: List[Checkin]) -> Optional[Checkin]:
        if not location:
            return None
        for c in checkins:
            if c.location == location:
                return c
        return None

    def _merge_by_timeline_and_location(self) -> List[MergedSegment]:
        segments: List[MergedSegment] = []
        matched_item_ids = set()

        sorted_checkins = sorted(
            [c for c in self.travel_day.checkins if c.get_start_dt()],
            key=lambda x: x.get_start_dt()
        )
        timed_items = self._get_all_timed_items()

        i = 0
        segment_counter = 0
        while i < len(sorted_checkins):
            current = sorted_checkins[i]
            merged_checkins = [current]
            j = i + 1

            while j < len(sorted_checkins):
                next_c = sorted_checkins[j]
                if next_c.location == current.location:
                    current_end = merged_checkins[-1].get_end_dt()
                    next_start = next_c.get_start_dt()
                    if current_end and next_start:
                        gap = (next_start - current_end).total_seconds() / 60
                        if gap <= 120:
                            merged_checkins.append(next_c)
                            j += 1
                            continue
                    elif not current_end or not next_start:
                        merged_checkins.append(next_c)
                        j += 1
                        continue
                break

            segment_counter += 1
            start_dt = merged_checkins[0].get_start_dt()
            end_dt = merged_checkins[-1].get_end_dt()
            if not end_dt and merged_checkins[-1].duration_minutes and start_dt:
                end_dt = start_dt + timedelta(minutes=merged_checkins[-1].duration_minutes)

            duration = 0
            if start_dt and end_dt:
                duration = int((end_dt - start_dt).total_seconds() / 60)
            elif merged_checkins[-1].duration_minutes:
                duration = merged_checkins[-1].duration_minutes

            segment = MergedSegment(
                segment_id=f"seg_{segment_counter:03d}",
                location=current.location,
                start_time=start_dt,
                end_time=end_dt,
                duration_minutes=duration,
                checkins=merged_checkins
            )

            for idx, (dt, typ, item) in enumerate(timed_items):
                if typ == "checkin":
                    continue
                if idx in matched_item_ids:
                    continue
                matched = False
                if start_dt and end_dt and start_dt <= dt <= end_dt:
                    matched = True
                elif hasattr(item, 'location') and item.location and item.location == current.location:
                    if start_dt and end_dt:
                        if dt < start_dt:
                            dist = (start_dt - dt).total_seconds() / 60
                        else:
                            dist = (dt - end_dt).total_seconds() / 60
                        if dist <= 180:
                            matched = True
                    else:
                        matched = True

                if matched:
                    matched_item_ids.add(idx)
                    if typ == "photo":
                        segment.photos.append(item)
                    elif typ == "expense":
                        segment.expenses.append(item)
                    elif typ == "favorite":
                        segment.favorites.append(item)
                    elif typ == "handwritten":
                        segment.handwritten.append(item)

            segments.append(segment)
            i = j

        untimed_checkins = [c for c in self.travel_day.checkins if not c.get_start_dt()]
        for c in untimed_checkins:
            matched = False
            for seg in segments:
                if seg.location == c.location:
                    seg.checkins.append(c)
                    matched = True
                    break
            if not matched:
                segment_counter += 1
                segments.append(MergedSegment(
                    segment_id=f"seg_{segment_counter:03d}",
                    location=c.location,
                    start_time=None,
                    end_time=None,
                    duration_minutes=c.duration_minutes or 0,
                    checkins=[c]
                ))

        for idx, (dt, typ, item) in enumerate(timed_items):
            if idx in matched_item_ids:
                continue
            if typ == "checkin":
                continue
            loc = getattr(item, 'location', None) or "未分类"
            segment_counter += 1
            seg = MergedSegment(
                segment_id=f"seg_{segment_counter:03d}",
                location=loc,
                start_time=dt,
                end_time=dt,
                duration_minutes=0
            )
            if typ == "photo":
                seg.photos.append(item)
            elif typ == "expense":
                seg.expenses.append(item)
            elif typ == "favorite":
                seg.favorites.append(item)
            elif typ == "handwritten":
                seg.handwritten.append(item)
            segments.append(seg)

        segments.sort(key=lambda s: s.start_time or datetime.max)
        return segments

    def _generate_segment_metadata(self, segments: List[MergedSegment]) -> List[MergedSegment]:
        for seg in segments:
            seg.title = self._generate_segment_title(seg)
            seg.highlights = self._generate_highlights(seg)
        return segments

    def _generate_segment_title(self, seg: MergedSegment) -> str:
        loc = seg.location
        total_photos = len(seg.photos)
        total_expenses = len(seg.expenses)

        if total_photos > 5 and total_expenses > 0:
            return f"{loc}深度游览与美食体验"
        elif total_photos > 3:
            return f"{loc}打卡随拍"
        elif any(f.location == loc for f in seg.favorites):
            return f"{loc}精选时刻"
        elif total_expenses > 0:
            categories = set(e.category for e in seg.expenses if e.category)
            if "餐饮" in categories or "美食" in categories:
                return f"{loc}美食探店"
            return f"{loc}消费记录"
        else:
            return f"{loc}游记片段"

    def _generate_highlights(self, seg: MergedSegment) -> List[str]:
        highlights = []

        if seg.duration_minutes:
            hours = seg.duration_minutes // 60
            mins = seg.duration_minutes % 60
            if hours > 0:
                time_str = f"{hours}小时{mins}分钟" if mins > 0 else f"{hours}小时"
            else:
                time_str = f"{mins}分钟"
            highlights.append(f"停留{time_str}")

        if seg.photos:
            highlights.append(f"拍摄{len(seg.photos)}张照片")

        if seg.expenses:
            total = sum(e.amount for e in seg.expenses)
            highlights.append(f"消费¥{total:.0f}")

        if seg.favorites:
            fav_reasons = [f.reason for f in seg.favorites if f.reason]
            if fav_reasons:
                highlights.append(f"收藏理由: {'; '.join(fav_reasons[:2])}")
            else:
                highlights.append("标记为收藏景点")

        if seg.handwritten:
            for h in seg.handwritten[:1]:
                content = h.content.strip()
                if len(content) > 30:
                    content = content[:30] + "..."
                highlights.append(f"手记: {content}")

        return highlights

    def _count_total_materials(self) -> int:
        return (
            len(self.travel_day.checkins) +
            len(self.travel_day.photos) +
            len(self.travel_day.expenses) +
            len(self.travel_day.favorites) +
            len(self.travel_day.handwritten) +
            len(self.sensitive_materials)
        )

    def _count_used_materials(self, segments: List[MergedSegment]) -> int:
        used = 0
        for seg in segments:
            used += len(seg.checkins)
            used += len(seg.photos)
            used += len(seg.expenses)
            used += len(seg.favorites)
            used += len(seg.handwritten)
        return used


def load_travel_day_from_dict(data: dict) -> TravelDay:
    known_locations = [
        Location(**loc) for loc in data.get("known_locations", [])
    ]

    checkins = []
    for c in data.get("checkins", []):
        privacy = c.get("privacy", "public")
        checkins.append(Checkin(
            location=c["location"],
            start_time=c.get("start_time"),
            end_time=c.get("end_time"),
            duration_minutes=c.get("duration_minutes"),
            privacy=PrivacyLevel(privacy),
            notes=c.get("notes"),
            material_id=c.get("material_id", "")
        ))

    photos = []
    for p in data.get("photos", []):
        privacy = p.get("privacy", "public")
        photos.append(PhotoNote(
            photo_id=p["photo_id"],
            location=p.get("location"),
            time=p.get("time"),
            note=p.get("note", ""),
            privacy=PrivacyLevel(privacy),
            material_id=p.get("material_id", "")
        ))

    expenses = []
    for e in data.get("expenses", []):
        privacy = e.get("privacy", "public")
        expenses.append(Expense(
            amount=float(e["amount"]),
            currency=e.get("currency", "CNY"),
            location=e.get("location"),
            time=e.get("time"),
            category=e.get("category"),
            description=e.get("description"),
            privacy=PrivacyLevel(privacy),
            material_id=e.get("material_id", "")
        ))

    favorites = []
    for f in data.get("favorites", []):
        privacy = f.get("privacy", "public")
        favorites.append(Favorite(
            location=f["location"],
            reason=f.get("reason"),
            time=f.get("time"),
            privacy=PrivacyLevel(privacy),
            material_id=f.get("material_id", "")
        ))

    handwritten = []
    for h in data.get("handwritten", []):
        privacy = h.get("privacy", "public")
        handwritten.append(HandwrittenNote(
            content=h["content"],
            time=h.get("time"),
            location=h.get("location"),
            privacy=PrivacyLevel(privacy),
            material_id=h.get("material_id", "")
        ))

    return TravelDay(
        date=data["date"],
        checkins=checkins,
        photos=photos,
        expenses=expenses,
        favorites=favorites,
        handwritten=handwritten,
        known_locations=known_locations
    )


def load_travel_day_from_json(filepath: str) -> TravelDay:
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    return load_travel_day_from_dict(data)
