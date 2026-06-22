import json
import uuid
from typing import List, Tuple, Dict, Optional, Any
from datetime import datetime, timedelta
from collections import defaultdict

from .models import (
    TravelDay, Checkin, PhotoNote, Expense, Favorite, HandwrittenNote,
    Location, MergedSegment, SensitiveMaterial, ProcessResult,
    PrivacyLevel, MaterialType, MaterialTypeStats,
    MemoryItem, PublicShareSuggestion, ConfirmationItem, ReshootSuggestion,
    UnusedPhoto, RecallPackage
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
        self.duplicate_materials: List[SensitiveMaterial] = []
        self.day_reference_date: Optional[datetime] = None
        self._parse_day_date()
        self._build_location_index()

    def _parse_day_date(self):
        for fmt in ["%Y-%m-%d", "%Y/%m/%d"]:
            try:
                self.day_reference_date = datetime.strptime(self.travel_day.date, fmt)
                return
            except ValueError:
                continue
        self.warnings.append(f"日期格式无法解析: {self.travel_day.date}，将使用当前日期作为参考")
        self.day_reference_date = datetime.now()

    def _build_location_index(self):
        self.location_index: Dict[str, str] = {}
        for canonical, aliases in HANGZHOU_LOCATION_ALIASES.items():
            self.location_index[canonical.lower()] = canonical
            for alias in aliases:
                self.location_index[alias.lower()] = canonical
        for loc in self.travel_day.known_locations:
            self.location_index[loc.name.lower()] = loc.name
            for alias in loc.aliases:
                self.location_index[alias.lower()] = loc.name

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
        self._normalize_locations()

        original_type_counts = self._count_materials_by_type()
        total_all = sum(original_type_counts.values())

        self._filter_sensitive_materials()
        self._validate_and_correct_times()

        duplicate_photos = self._detect_duplicate_photos()
        self._merge_duplicate_photos(duplicate_photos)

        segments = self._merge_by_timeline_and_location()
        segments = self._generate_segment_metadata(segments)

        public_type_counts = self._count_materials_by_type()
        used_type_counts = self._count_used_materials_by_type(segments)
        used = self._count_used_materials(segments)
        total_public = sum(public_type_counts.values())

        if used > total_public:
            used = total_public

        self.warnings = list(dict.fromkeys(self.warnings))
        self.corrections = list(dict.fromkeys(self.corrections))

        self.sensitive_materials.extend(self.duplicate_materials)

        type_stats = {}
        for mtype in MaterialType:
            orig = original_type_counts.get(mtype, 0)
            used_count = used_type_counts.get(mtype, 0)
            sens_count = len([
                sm for sm in self.sensitive_materials
                if sm.material_type == mtype and sm.reason.startswith("隐私级别")
            ])
            dup_count = len([
                sm for sm in self.sensitive_materials
                if sm.material_type == mtype and sm.reason.startswith("重复照片")
            ])
            type_stats[mtype] = MaterialTypeStats(
                material_type=mtype,
                total=orig,
                used=used_count,
                sensitive=sens_count + dup_count
            )

        return ProcessResult(
            segments=segments,
            sensitive_materials=self.sensitive_materials,
            total_materials=total_all,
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
        ref_date = self.day_reference_date
        all_times = []

        for c in self.travel_day.checkins:
            if c.start_time:
                dt = c.get_start_dt(ref_date)
                if dt:
                    all_times.append((dt, c, "start"))
            if c.end_time:
                dt = c.get_end_dt(ref_date)
                if dt:
                    all_times.append((dt, c, "end"))
        for p in self.travel_day.photos:
            if p.time:
                dt = p.get_time_dt(ref_date)
                if dt:
                    all_times.append((dt, p, "photo"))
        for e in self.travel_day.expenses:
            if e.time:
                dt = e.get_time_dt(ref_date)
                if dt:
                    all_times.append((dt, e, "expense"))
        for f in self.travel_day.favorites:
            if f.time:
                dt = f.get_time_dt(ref_date)
                if dt:
                    all_times.append((dt, f, "favorite"))
        for h in self.travel_day.handwritten:
            if h.time:
                dt = h.get_time_dt(ref_date)
                if dt:
                    all_times.append((dt, h, "handwritten"))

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
                f"检测到跨天行程（时间跨度约 {delta.days} 天），已按时间顺序保留并校正日期。"
            )

        has_cross_day = False
        late_night = any(t[0].hour >= 22 for t in all_times)
        early_morning = any(t[0].hour <= 2 for t in all_times)
        if late_night and early_morning:
            has_cross_day = True

        for c in self.travel_day.checkins:
            if c.start_time and c.end_time:
                start = c.get_start_dt(ref_date)
                end = c.get_end_dt(ref_date)
                if start and end and end < start and start.hour > 12 and end.hour < 12:
                    has_cross_day = True
                    break

        def _format_time(dt: datetime, original_str: str) -> str:
            if " " in original_str:
                return dt.strftime("%Y-%m-%d %H:%M")
            return dt.strftime("%H:%M")

        def _get_type_label(obj) -> str:
            if isinstance(obj, Checkin):
                return "打卡点"
            elif isinstance(obj, PhotoNote):
                return "照片"
            elif isinstance(obj, Expense):
                return "消费记录"
            elif isinstance(obj, Favorite):
                return "收藏"
            elif isinstance(obj, HandwrittenNote):
                return "手记"
            return "记录"

        def _correct_date_if_needed(dt: datetime, obj, field_name: str, original_str: str) -> datetime:
            if dt.date() != ref_date.date():
                if has_cross_day and dt.hour < 12:
                    corrected = dt.replace(
                        year=ref_date.year,
                        month=ref_date.month,
                        day=ref_date.day
                    ) + timedelta(days=1)
                    self.corrections.append(
                        f"{_get_type_label(obj)} {self._get_obj_desc(obj)} 跨天记录，已校正为次日 {corrected.strftime('%Y-%m-%d %H:%M')}"
                    )
                else:
                    corrected = dt.replace(
                        year=ref_date.year,
                        month=ref_date.month,
                        day=ref_date.day
                    )
                    self.corrections.append(
                        f"{_get_type_label(obj)} {self._get_obj_desc(obj)} 时间日期与行程日期不符，已校正为 {ref_date.date()}"
                    )
                return corrected
            return dt

        cross_day_adjusted = set()

        for c in self.travel_day.checkins:
            if not c.start_time and not c.end_time:
                inferred = self._infer_time_for_location(c.location, all_times)
                if inferred:
                    c.start_time = _format_time(inferred, "00:00")
                    self.corrections.append(
                        f"打卡点 '{c.location}' 缺少时间信息，已根据上下文推断为 {c.start_time}"
                    )
                else:
                    self.warnings.append(f"打卡点 '{c.location}' 缺少时间信息，已置于时间线末尾")
                continue

            if c.start_time and c.end_time:
                start = c.get_start_dt(ref_date)
                end = c.get_end_dt(ref_date)
                if start and end and end < start:
                    if has_cross_day or (end.hour < 12 and start.hour > 12):
                        end = end + timedelta(days=1)
                        self.corrections.append(
                            f"打卡点 '{c.location}' 跨天行程，已将结束时间校正为次日 {end.strftime('%Y-%m-%d %H:%M')}"
                        )
                        if " " in c.end_time:
                            c.end_time = end.strftime("%Y-%m-%d %H:%M")
                        else:
                            c.end_time = (ref_date + timedelta(days=1)).strftime("%Y-%m-%d") + " " + c.end_time
                        cross_day_adjusted.add(c.material_id)
                    else:
                        self.corrections.append(
                            f"打卡点 '{c.location}' 结束时间早于开始时间，已自动交换"
                        )
                        c.start_time, c.end_time = c.end_time, c.start_time

            if c.start_time and c.material_id not in cross_day_adjusted:
                dt = c.get_start_dt(ref_date)
                if dt:
                    corrected = _correct_date_if_needed(dt, c, "start_time", c.start_time)
                    if corrected != dt:
                        c.start_time = _format_time(corrected, c.start_time)

            if c.end_time and c.material_id not in cross_day_adjusted:
                dt = c.get_end_dt(ref_date)
                if dt:
                    corrected = _correct_date_if_needed(dt, c, "end_time", c.end_time)
                    if corrected != dt:
                        c.end_time = _format_time(corrected, c.end_time)

        timed_items = [
            (self.travel_day.photos, "time", "照片"),
            (self.travel_day.expenses, "time", "消费记录"),
            (self.travel_day.favorites, "time", "收藏"),
            (self.travel_day.handwritten, "time", "手记"),
        ]

        for items, time_field, desc in timed_items:
            for item in items:
                t = getattr(item, time_field)
                if t:
                    dt = item.get_time_dt(ref_date)
                    if dt:
                        if has_cross_day and dt.hour < 12 and " " not in t:
                            corrected = dt + timedelta(days=1)
                            self.corrections.append(
                                f"{_get_type_label(item)} {self._get_obj_desc(item)} 跨天记录，已校正为次日 {corrected.strftime('%Y-%m-%d %H:%M')}"
                            )
                            setattr(item, time_field, _format_time(corrected, t))
                        else:
                            corrected = _correct_date_if_needed(dt, item, time_field, t)
                            if corrected != dt:
                                setattr(item, time_field, _format_time(corrected, t))

    def _get_obj_desc(self, obj) -> str:
        if hasattr(obj, 'location') and obj.location:
            return f"'{obj.location}'"
        if hasattr(obj, 'note') and obj.note:
            return f"备注 '{obj.note[:20]}...'"
        if hasattr(obj, 'content') and obj.content:
            return f"手记 '{obj.content[:20]}...'"
        return obj.material_id if hasattr(obj, 'material_id') else "记录"

    def _infer_time_for_location(self, location: str, all_times: List[Tuple[datetime, Any, str]]) -> Optional[datetime]:
        if not location:
            return None
        loc_times = []
        for dt, obj, tag in all_times:
            if hasattr(obj, 'location') and obj.location == location:
                loc_times.append(dt)
        if loc_times:
            return sorted(loc_times)[len(loc_times) // 2]

        location_times = defaultdict(list)
        for dt, obj, tag in all_times:
            if hasattr(obj, 'location') and obj.location:
                location_times[obj.location].append(dt)

        sorted_locs = sorted(location_times.keys(), key=lambda l: min(location_times[l]))
        for i, loc in enumerate(sorted_locs):
            if loc == location and i > 0:
                prev_loc = sorted_locs[i - 1]
                prev_times = location_times[prev_loc]
                return max(prev_times) + timedelta(minutes=30)
            elif loc == location and i == 0 and len(sorted_locs) > 1:
                next_loc = sorted_locs[1]
                next_times = location_times[next_loc]
                return min(next_times) - timedelta(minutes=30)

        if all_times:
            return max(all_times, key=lambda x: x[0])[0] + timedelta(minutes=30)
        return None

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

    def _detect_duplicate_photos(self) -> List[List[PhotoNote]]:
        ref_date = self.day_reference_date
        photos = self.travel_day.photos
        duplicate_groups: List[List[PhotoNote]] = []
        processed = set()

        for i, p1 in enumerate(photos):
            if i in processed:
                continue
            group = [p1]
            for j, p2 in enumerate(photos[i + 1:], i + 1):
                if j in processed:
                    continue
                if self._is_duplicate_photo(p1, p2, ref_date):
                    group.append(p2)
                    processed.add(j)
            if len(group) > 1:
                duplicate_groups.append(group)
                processed.add(i)

        return duplicate_groups

    def _is_duplicate_photo(self, p1: PhotoNote, p2: PhotoNote, ref_date: datetime) -> bool:
        if p1.photo_id and p2.photo_id and p1.photo_id == p2.photo_id:
            return True

        t1 = p1.get_time_dt(ref_date)
        t2 = p2.get_time_dt(ref_date)
        loc1 = (p1.location or "").strip().lower()
        loc2 = (p2.location or "").strip().lower()
        note1 = (p1.note or "").strip().lower()
        note2 = (p2.note or "").strip().lower()

        if note1 and note2 and note1 == note2:
            if loc1 and loc2 and loc1 == loc2:
                if not t1 or not t2 or abs((t1 - t2).total_seconds()) < 600:
                    return True
            elif not loc1 and not loc2:
                if not t1 or not t2 or abs((t1 - t2).total_seconds()) < 600:
                    return True

        if t1 and t2 and abs((t1 - t2).total_seconds()) < 60:
            if loc1 and loc2 and loc1 == loc2:
                if not note1 or not note2 or note1 == note2 or (note1 in note2 or note2 in note1):
                    return True

        if not t1 and not t2 and not loc1 and not loc2 and note1 and note2 and note1 == note2:
            return True

        return False

    def _merge_duplicate_photos(self, duplicate_groups: List[List[PhotoNote]]):
        for group in duplicate_groups:
            if len(group) > 1:
                primary = group[0]
                dup_ids = [p.photo_id for p in group[1:]]
                self.corrections.append(
                    f"检测到重复照片 ({len(group)}张): {', '.join(dup_ids)}，已合并至 {primary.photo_id}"
                )
                for dup in group[1:]:
                    self.duplicate_materials.append(SensitiveMaterial(
                        material_type=MaterialType.PHOTO,
                        material_id=dup.material_id,
                        reason="重复照片备注，已合并",
                        description=f"重复照片已合并至: {primary.material_id} - {dup.note[:30] if dup.note else dup.photo_id}"
                    ))
                    self.travel_day.photos.remove(dup)

    def _get_all_timed_items(self):
        ref_date = self.day_reference_date
        items = []
        for c in self.travel_day.checkins:
            dt = c.get_start_dt(ref_date)
            if dt:
                items.append((dt, "checkin", c))
        for p in self.travel_day.photos:
            dt = p.get_time_dt(ref_date)
            if dt:
                items.append((dt, "photo", p))
        for e in self.travel_day.expenses:
            dt = e.get_time_dt(ref_date)
            if dt:
                items.append((dt, "expense", e))
        for f in self.travel_day.favorites:
            dt = f.get_time_dt(ref_date)
            if dt:
                items.append((dt, "favorite", f))
        for h in self.travel_day.handwritten:
            dt = h.get_time_dt(ref_date)
            if dt:
                items.append((dt, "handwritten", h))
        items.sort(key=lambda x: x[0])
        return items

    def _find_checkin_for_time(self, items_time: datetime, checkins: List[Checkin]) -> Optional[Checkin]:
        ref_date = self.day_reference_date
        for c in checkins:
            start = c.get_start_dt(ref_date)
            end = c.get_end_dt(ref_date)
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
        ref_date = self.day_reference_date
        segments: List[MergedSegment] = []
        matched_item_ids = set()

        sorted_checkins = sorted(
            [c for c in self.travel_day.checkins if c.get_start_dt(ref_date)],
            key=lambda x: x.get_start_dt(ref_date)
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
                    current_end = merged_checkins[-1].get_end_dt(ref_date)
                    next_start = next_c.get_start_dt(ref_date)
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
            start_dt = merged_checkins[0].get_start_dt(ref_date)
            end_dt = merged_checkins[-1].get_end_dt(ref_date)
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

        untimed_checkins = [c for c in self.travel_day.checkins if not c.get_start_dt(ref_date)]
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

        untimed_photos = [p for p in self.travel_day.photos if not p.get_time_dt(ref_date)]
        for p in untimed_photos:
            matched = False
            for seg in segments:
                if p.location and seg.location == p.location:
                    seg.photos.append(p)
                    matched = True
                    break
            if not matched and p.location:
                segment_counter += 1
                segments.append(MergedSegment(
                    segment_id=f"seg_{segment_counter:03d}",
                    location=p.location,
                    start_time=None,
                    end_time=None,
                    duration_minutes=0,
                    photos=[p]
                ))

        untimed_expenses = [e for e in self.travel_day.expenses if not e.get_time_dt(ref_date)]
        for e in untimed_expenses:
            matched = False
            for seg in segments:
                if e.location and seg.location == e.location:
                    seg.expenses.append(e)
                    matched = True
                    break
            if not matched and e.location:
                segment_counter += 1
                segments.append(MergedSegment(
                    segment_id=f"seg_{segment_counter:03d}",
                    location=e.location,
                    start_time=None,
                    end_time=None,
                    duration_minutes=0,
                    expenses=[e]
                ))

        untimed_favorites = [f for f in self.travel_day.favorites if not f.get_time_dt(ref_date)]
        for f in untimed_favorites:
            matched = False
            for seg in segments:
                if f.location and seg.location == f.location:
                    seg.favorites.append(f)
                    matched = True
                    break
            if not matched and f.location:
                segment_counter += 1
                segments.append(MergedSegment(
                    segment_id=f"seg_{segment_counter:03d}",
                    location=f.location,
                    start_time=None,
                    end_time=None,
                    duration_minutes=0,
                    favorites=[f]
                ))

        untimed_handwritten = [h for h in self.travel_day.handwritten if not h.get_time_dt(ref_date)]
        for h in untimed_handwritten:
            matched = False
            for seg in segments:
                if h.location and seg.location == h.location:
                    seg.handwritten.append(h)
                    matched = True
                    break
            if not matched and h.location:
                segment_counter += 1
                segments.append(MergedSegment(
                    segment_id=f"seg_{segment_counter:03d}",
                    location=h.location,
                    start_time=None,
                    end_time=None,
                    duration_minutes=0,
                    handwritten=[h]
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


class RecallPackageGenerator:
    def __init__(self, travel_day: TravelDay, process_result: ProcessResult):
        self.travel_day = travel_day
        self.result = process_result
        self.segments = process_result.segments
        self.used_material_ids = self._collect_used_material_ids()

    def _collect_used_material_ids(self) -> set:
        used = set()
        for seg in self.segments:
            for c in seg.checkins:
                used.add(c.material_id)
            for p in seg.photos:
                used.add(p.material_id)
            for e in seg.expenses:
                used.add(e.material_id)
            for f in seg.favorites:
                used.add(f.material_id)
            for h in seg.handwritten:
                used.add(h.material_id)
        return used

    def _format_time_range(self, seg: MergedSegment) -> str:
        if seg.start_time and seg.end_time:
            return f"{seg.start_time.strftime('%H:%M')} - {seg.end_time.strftime('%H:%M')}"
        elif seg.start_time:
            return seg.start_time.strftime('%H:%M')
        return "时间未记录"

    def generate(self) -> RecallPackage:
        memory_items = self._extract_memory_items()
        unused_photos = self._identify_unused_photos()
        favorite_locations = self._collect_favorite_locations()
        public_suggestions = self._generate_public_suggestions(memory_items, favorite_locations)
        confirmation_items = self._identify_confirmation_items()
        reshoot_suggestions = self._generate_reshoot_suggestions()

        return RecallPackage(
            date=self.travel_day.date,
            memory_items=memory_items,
            public_suggestions=public_suggestions,
            confirmation_items=confirmation_items,
            reshoot_suggestions=reshoot_suggestions,
            unused_photos=unused_photos,
            favorite_locations=favorite_locations,
            hidden_material_count=len(self.result.sensitive_materials),
            total_materials=self.result.total_materials
        )

    def _extract_memory_items(self) -> List[MemoryItem]:
        items: List[MemoryItem] = []

        for seg in self.segments:
            time_range = self._format_time_range(seg)

            for c in seg.checkins:
                if c.notes:
                    emotion = self._detect_emotion(c.notes)
                    items.append(MemoryItem(
                        location=seg.location,
                        time_range=time_range,
                        memory_type="打卡记录",
                        content=c.notes,
                        source_segment_id=seg.segment_id,
                        source_material_id=c.material_id,
                        emotion_hint=emotion,
                        re_shareable=True
                    ))

            for p in seg.photos:
                if p.note:
                    items.append(MemoryItem(
                        location=seg.location,
                        time_range=time_range,
                        memory_type="照片回忆",
                        content=f"📷 {p.note}",
                        source_segment_id=seg.segment_id,
                        source_material_id=p.material_id,
                        emotion_hint=self._detect_emotion(p.note),
                        re_shareable=True
                    ))

            for f in seg.favorites:
                content = f.reason or f"标记为收藏：{f.location}"
                items.append(MemoryItem(
                    location=seg.location,
                    time_range=time_range,
                    memory_type="收藏景点",
                    content=f"⭐ {content}",
                    source_segment_id=seg.segment_id,
                    source_material_id=f.material_id,
                    emotion_hint="推荐",
                    re_shareable=True
                ))

            for h in seg.handwritten:
                emotion = self._detect_emotion(h.content)
                items.append(MemoryItem(
                    location=seg.location,
                    time_range=time_range,
                    memory_type="手写手记",
                    content=f"✍️ {h.content}",
                    source_segment_id=seg.segment_id,
                    source_material_id=h.material_id,
                    emotion_hint=emotion,
                    re_shareable=True
                ))

        return items

    def _detect_emotion(self, text: str) -> str:
        positive_words = ["美", "好", "喜欢", "开心", "赞", "绝", "爽", "棒", "值", "推荐", "诗意", "壮观", "有意思", "嗨"]
        negative_words = ["累", "遗憾", "可惜", "人多", "挤"]
        text_lower = text.lower()
        for w in positive_words:
            if w in text_lower:
                return "美好/推荐"
        for w in negative_words:
            if w in text_lower:
                return "感慨"
        return "日常记录"

    def _identify_unused_photos(self) -> List[UnusedPhoto]:
        unused: List[UnusedPhoto] = []
        for p in self.travel_day.photos:
            if p.material_id not in self.used_material_ids:
                reason = "时间线未匹配到对应行程段"
                score = 3
                if p.note:
                    score += 2
                    reason = "有文字备注但未编入行程"
                if p.location and p.location != "未分类":
                    score += 1
                if p.time:
                    score += 1
                unused.append(UnusedPhoto(
                    photo_id=p.photo_id,
                    location=p.location or "未知地点",
                    time=p.time or "时间未记录",
                    note=p.note or "无备注",
                    reason_unused=reason,
                    reusability_score=min(score, 10)
                ))
        return sorted(unused, key=lambda x: -x.reusability_score)

    def _collect_favorite_locations(self) -> List[str]:
        favs = []
        for f in self.travel_day.favorites:
            if f.location and f.location not in favs:
                favs.append(f.location)
        for seg in self.segments:
            if seg.favorites:
                for f in seg.favorites:
                    if f.location and f.location not in favs:
                        favs.append(f.location)
        return favs

    def _generate_public_suggestions(
        self, memory_items: List[MemoryItem], favorite_locations: List[str]
    ) -> List[PublicShareSuggestion]:
        suggestions: List[PublicShareSuggestion] = []

        if favorite_locations:
            suggestions.append(PublicShareSuggestion(
                title=f"{self.travel_day.date} 杭州收藏景点推荐",
                reason="收藏景点通常体验较好，适合做攻略分享",
                recommended_platforms=["小红书", "大众点评", "朋友圈"],
                related_locations=favorite_locations,
                privacy_risk="low",
                action_suggestion=f"整理 {len(favorite_locations)} 个收藏地点，配上理由和照片做成攻略帖"
            ))

        photo_memories = [m for m in memory_items if m.memory_type == "照片回忆"]
        if len(photo_memories) >= 3:
            photo_locs = list(dict.fromkeys([m.location for m in photo_memories if m.location]))
            suggestions.append(PublicShareSuggestion(
                title=f"{self.travel_day.date} 杭州随拍集锦",
                reason=f"有 {len(photo_memories)} 条带备注的照片回忆，视觉冲击力强",
                recommended_platforms=["朋友圈", "Instagram", "微博"],
                related_locations=photo_locs[:5],
                privacy_risk="low",
                action_suggestion="挑选 6-9 张照片，按时间线拼接成九宫格"
            ))

        handwritten_memories = [m for m in memory_items if m.memory_type == "手写手记"]
        if handwritten_memories:
            hw_locs = list(dict.fromkeys([m.location for m in handwritten_memories if m.location]))
            suggestions.append(PublicShareSuggestion(
                title="杭州漫游随笔",
                reason="手写手记带有个人情感温度，适合走心分享",
                recommended_platforms=["小红书", "豆瓣日记", "个人公众号"],
                related_locations=hw_locs,
                privacy_risk="medium",
                action_suggestion="把手记内容润色成散文，配上氛围感照片"
            ))

        return suggestions

    def _identify_confirmation_items(self) -> List[ConfirmationItem]:
        items: List[ConfirmationItem] = []

        for sm in self.result.sensitive_materials:
            if sm.reason.startswith("隐私级别"):
                items.append(ConfirmationItem(
                    content_summary=sm.description,
                    material_type=sm.material_type,
                    material_id=sm.material_id,
                    location=self._extract_location_from_description(sm.description),
                    confirmation_type="privacy",
                    reason=f"该素材原标记为{sm.reason.split(': ')[-1]}，请确认是否可用于二次分享"
                ))
            elif sm.reason.startswith("重复照片"):
                items.append(ConfirmationItem(
                    content_summary=sm.description,
                    material_type=sm.material_type,
                    material_id=sm.material_id,
                    confirmation_type="duplicate",
                    reason="该照片与其他照片重复，请确认是否单独使用"
                ))

        ambiguous_memories = []
        for seg in self.segments:
            for c in seg.checkins:
                if c.notes and self._has_private_indicators(c.notes):
                    ambiguous_memories.append((c.material_id, c.location, c.notes, MaterialType.CHECKIN))
            for h in seg.handwritten:
                if self._has_private_indicators(h.content):
                    ambiguous_memories.append((h.material_id, h.location or "", h.content, MaterialType.HANDWRITTEN))

        for mid, loc, content, mtype in ambiguous_memories:
            summary = content[:30] + "..." if len(content) > 30 else content
            items.append(ConfirmationItem(
                content_summary=summary,
                material_type=mtype,
                material_id=mid,
                location=loc,
                confirmation_type="ambiguous_content",
                reason="内容中可能含有个人隐私信息，请确认是否可公开"
            ))

        return items

    def _has_private_indicators(self, text: str) -> bool:
        indicators = ["私人", "秘密", "不要", "别告诉", "个人日记", "内部", "家人", "宝贝", "小朋友的名字"]
        text_lower = text.lower()
        return any(ind in text_lower for ind in indicators)

    def _extract_location_from_description(self, desc: str) -> str:
        for loc in self.travel_day.checkins + self.travel_day.favorites:
            if hasattr(loc, 'location') and loc.location and loc.location in desc:
                return loc.location
        for p in self.travel_day.photos:
            if p.location and p.location in desc:
                return p.location
        return ""

    def _generate_reshoot_suggestions(self) -> List[ReshootSuggestion]:
        suggestions: List[ReshootSuggestion] = []
        seg_locations = [s.location for s in self.segments if s.location and s.location != "未分类"]
        unique_locs = list(dict.fromkeys(seg_locations))

        for loc in unique_locs:
            seg = next((s for s in self.segments if s.location == loc), None)
            if not seg:
                continue

            if len(seg.photos) == 0:
                suggestions.append(ReshootSuggestion(
                    location=loc,
                    missing_aspect="缺少现场照片",
                    reason=f"{loc}行程段没有匹配到任何照片记录",
                    priority="high",
                    example_scene=f"下次到访 {loc} 时，拍 2-3 张标志性风景照"
                ))
            elif len(seg.photos) < 2:
                suggestions.append(ReshootSuggestion(
                    location=loc,
                    missing_aspect="照片数量偏少",
                    reason=f"{loc}仅 {len(seg.photos)} 张照片，缺乏多角度记录",
                    priority="medium",
                    example_scene="可以补充远景、近景、细节特写各一张"
                ))

            if not seg.favorites and not any(c.notes for c in seg.checkins):
                suggestions.append(ReshootSuggestion(
                    location=loc,
                    missing_aspect="缺少个人感受记录",
                    reason=f"{loc}没有打卡备注或收藏标记，回忆点不够鲜明",
                    priority="medium",
                    example_scene="下次去可以简单写一两句当时的心情或感受"
                ))

        return suggestions
