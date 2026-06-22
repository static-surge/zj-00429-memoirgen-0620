import json
from typing import List, Dict, Any
from datetime import datetime

from .models import (
    ProcessResult, MergedSegment, MemoirOutput, SensitiveMaterial,
    MaterialType, ShareStyle, CoverageReport, CoverageItem,
    RecallPackage, MemoryItem, PublicShareSuggestion, ConfirmationItem,
    ReshootSuggestion, UnusedPhoto
)


STYLE_CONFIG: Dict[ShareStyle, Dict[str, Any]] = {
    ShareStyle.GENERAL: {
        "label": "通用分享",
        "title_prefix": "杭州{date}游记",
        "title_with_locs": "杭州{date}游记：{locs}",
        "summary_intro": "今日共打卡{count}个景点",
        "tone_markers": [],
        "segment_title_patterns": [
            (lambda s: len(s.photos) > 5 and len(s.expenses) > 0, "{loc}深度游览"),
            (lambda s: len(s.photos) > 3, "{loc}打卡随拍"),
            (lambda s: any(f.location == s.location for f in s.favorites), "{loc}精选时刻"),
            (lambda s: len(s.expenses) > 0, "{loc}消费记录"),
        ],
        "segment_title_default": "{loc}游记片段",
        "highlight_prefix": "",
        "sensitive_label": "已隐去的敏感素材",
        "sensitive_intro": "共 {count} 项素材因隐私设置或重复被隐去",
        "recommended_min": {
            MaterialType.CHECKIN: 2,
            MaterialType.PHOTO: 3,
            MaterialType.EXPENSE: 1,
            MaterialType.FAVORITE: 0,
            MaterialType.HANDWRITTEN: 0,
        },
        "style_suggestions": [],
    },
    ShareStyle.FAMILY_TOUR: {
        "label": "亲子游分享",
        "title_prefix": "带娃玩杭州｜{date}亲子游记",
        "title_with_locs": "带娃玩杭州｜{date} {locs}亲子打卡",
        "summary_intro": "今天带娃打卡了{count}个地方",
        "tone_markers": [
            ("小朋友", "宝贝"),
            ("特别", "超"),
            ("很开心", "玩嗨了"),
            ("有趣", "太有意思了"),
        ],
        "segment_title_patterns": [
            (lambda s: any("小朋友" in (getattr(c, "notes", "") or "") for c in s.checkins), "{loc}亲子欢乐时光"),
            (lambda s: any("体验" in (f.reason or "") for f in s.favorites), "{loc}亲子体验"),
            (lambda s: len(s.photos) > 5, "{loc}萌娃随拍"),
            (lambda s: len(s.expenses) > 0, "{loc}亲子消费明细"),
        ],
        "segment_title_default": "{loc}亲子游片段",
        "highlight_prefix": "👨‍👩‍👧 ",
        "sensitive_label": "保护家庭隐私已隐去的素材",
        "sensitive_intro": "共 {count} 项涉及家庭隐私的素材已贴心隐去（保护宝贝和家人信息安全）",
        "recommended_min": {
            MaterialType.CHECKIN: 2,
            MaterialType.PHOTO: 6,
            MaterialType.EXPENSE: 2,
            MaterialType.FAVORITE: 1,
            MaterialType.HANDWRITTEN: 1,
        },
        "style_suggestions": [
            "亲子游建议多拍一些小朋友的互动瞬间（建议6张以上照片）",
            "可以收藏1-2个小朋友最爱的景点，方便日后回忆",
            "手写记录一段小朋友的童言趣语，会让游记更生动",
        ],
    },
    ShareStyle.FOOD_TOUR: {
        "label": "美食探店分享",
        "title_prefix": "杭州吃货日记｜{date}美食探店",
        "title_with_locs": "杭州吃货日记｜{date} {locs}觅食记",
        "summary_intro": "今日探店{count}家，吃到爽",
        "tone_markers": [
            ("好吃", "绝了"),
            ("不错", "太赞了"),
            ("消费", "花了"),
            ("餐饮", "美食"),
        ],
        "segment_title_patterns": [
            (lambda s: any(e.category in ("美食", "餐饮") for e in s.expenses), "{loc}美食探店"),
            (lambda s: any("吃" in (p.note or "") for p in s.photos), "{loc}美食打卡"),
            (lambda s: len(s.expenses) > 2, "{loc}吃货天堂"),
            (lambda s: any("美食" in (f.reason or "") for f in s.favorites), "{loc}必吃榜推荐"),
        ],
        "segment_title_default": "{loc}觅食记录",
        "highlight_prefix": "🍜 ",
        "sensitive_label": "隐去的私密探店素材",
        "sensitive_intro": "共 {count} 项涉及私人宴请或内部场所的素材已隐去（保留纯粹的美食分享）",
        "recommended_min": {
            MaterialType.CHECKIN: 2,
            MaterialType.PHOTO: 5,
            MaterialType.EXPENSE: 4,
            MaterialType.FAVORITE: 1,
            MaterialType.HANDWRITTEN: 1,
        },
        "style_suggestions": [
            "美食探店建议每道菜都拍照记录（建议5张以上美食特写）",
            "尽量记录每笔餐饮消费（建议4条以上消费记录）",
            "收藏1家最推荐的餐厅，并手写一段真实口感点评",
        ],
    },
    ShareStyle.CITY_WALK: {
        "label": "城市漫步分享",
        "title_prefix": "漫步杭州｜{date}城市漫游",
        "title_with_locs": "漫步杭州｜{date} {locs} Citywalk",
        "summary_intro": "今天慢慢逛了{count}个地方",
        "tone_markers": [
            ("拍照", "记录"),
            ("游览", "漫步"),
            ("打卡", "邂逅"),
            ("热闹", "有烟火气"),
        ],
        "segment_title_patterns": [
            (lambda s: any(x in s.location for x in ["湖", "堤", "塔"]), "{loc}风景独好"),
            (lambda s: any("写" in (h.content or "") for h in s.handwritten), "{loc}随笔记录"),
            (lambda s: len(s.photos) > 4, "{loc}随拍集锦"),
            (lambda s: any(f.location == s.location for f in s.favorites), "{loc}私藏推荐"),
        ],
        "segment_title_default": "{loc}漫步片段",
        "highlight_prefix": "🚶 ",
        "sensitive_label": "隐去的私人据点素材",
        "sensitive_intro": "共 {count} 项私人据点或内心独白已隐去（保留可公开分享的漫步路线）",
        "recommended_min": {
            MaterialType.CHECKIN: 3,
            MaterialType.PHOTO: 6,
            MaterialType.EXPENSE: 1,
            MaterialType.FAVORITE: 2,
            MaterialType.HANDWRITTEN: 2,
        },
        "style_suggestions": [
            "城市漫步建议多走几个点（建议3个以上打卡点），形成完整路线",
            "沿途风景多拍照（建议6张以上），包括建筑、街景、路人",
            "收藏2处以上私藏好店或秘境，并手写记录当时的心情和感受",
        ],
    },
}

MATERIAL_TYPE_LABELS: Dict[MaterialType, str] = {
    MaterialType.CHECKIN: "打卡点",
    MaterialType.PHOTO: "照片",
    MaterialType.EXPENSE: "消费记录",
    MaterialType.FAVORITE: "收藏",
    MaterialType.HANDWRITTEN: "手写手记",
}


class MemoirGenerator:
    def __init__(self, process_result: ProcessResult, date: str,
                 share_style: ShareStyle = ShareStyle.GENERAL):
        self.result = process_result
        self.date = date
        self.share_style = share_style
        self.style_cfg = STYLE_CONFIG.get(share_style, STYLE_CONFIG[ShareStyle.GENERAL])

    def generate(self) -> MemoirOutput:
        title = self._generate_title()
        summary = self._generate_summary()
        segments_output = self._format_segments()
        sensitive_output = self._format_sensitive_materials()
        coverage_report = self._generate_coverage_report()

        coverage_rate = 0.0
        if self.result.total_materials > 0:
            coverage_rate = self.result.used_materials / self.result.total_materials

        return MemoirOutput(
            title=title,
            date=self.date,
            summary=summary,
            share_style=self.share_style,
            segments=segments_output,
            sensitive_materials=sensitive_output,
            coverage_rate=coverage_rate,
            coverage_report=coverage_report,
            warnings=self.result.warnings,
            corrections=self.result.corrections
        )

    def _apply_tone(self, text: str) -> str:
        for old, new in self.style_cfg.get("tone_markers", []):
            text = text.replace(old, new)
        return text

    def _generate_title(self) -> str:
        segments = self.result.segments
        if not segments:
            return self.style_cfg["title_prefix"].format(date=self.date)

        locations = [s.location for s in segments if s.location and s.location != "未分类"]
        unique_locations = list(dict.fromkeys(locations))

        if len(unique_locations) >= 3:
            main_locs = "、".join(unique_locations[:3])
            locs_str = f"{main_locs}等{len(unique_locations)}处"
        elif len(unique_locations) == 2:
            locs_str = f"{unique_locations[0]}与{unique_locations[1]}"
        elif len(unique_locations) == 1:
            locs_str = f"{unique_locations[0]}"
        else:
            return self.style_cfg["title_prefix"].format(date=self.date)

        return self.style_cfg["title_with_locs"].format(date=self.date, locs=locs_str)

    def _generate_summary(self) -> str:
        segments = self.result.segments
        if not segments:
            return self._apply_tone("这是一次没有记录的杭州之行。")

        total_duration = sum(s.duration_minutes for s in segments)
        total_photos = sum(len(s.photos) for s in segments)
        total_expenses = sum(sum(e.amount for e in s.expenses) for s in segments)
        locations_count = len(set(s.location for s in segments if s.location != "未分类"))

        hours = total_duration // 60
        mins = total_duration % 60
        time_str = ""
        if hours > 0 and mins > 0:
            time_str = f"{hours}小时{mins}分钟"
        elif hours > 0:
            time_str = f"{hours}小时"
        elif mins > 0:
            time_str = f"{mins}分钟"

        parts = []
        parts.append(self.style_cfg["summary_intro"].format(count=locations_count))
        if time_str:
            parts.append(f"累计逛了{time_str}")
        if total_photos > 0:
            parts.append(f"拍了{total_photos}张照片")
        if total_expenses > 0:
            parts.append(f"总共花了¥{total_expenses:.0f}")

        return self._apply_tone("，".join(parts) + "。")

    def _format_time_range(self, segment: MergedSegment) -> str:
        if segment.start_time and segment.end_time:
            return f"{segment.start_time.strftime('%H:%M')} - {segment.end_time.strftime('%H:%M')}"
        elif segment.start_time:
            return f"{segment.start_time.strftime('%H:%M')}"
        return "时间未记录"

    def _generate_segment_title(self, seg: MergedSegment) -> str:
        loc = seg.location
        for predicate, pattern in self.style_cfg["segment_title_patterns"]:
            if predicate(seg):
                return pattern.format(loc=loc)
        return self.style_cfg["segment_title_default"].format(loc=loc)

    def _generate_segment_highlights(self, seg: MergedSegment) -> List[str]:
        highlights = []
        prefix = self.style_cfg.get("highlight_prefix", "")

        if seg.duration_minutes:
            hours = seg.duration_minutes // 60
            mins = seg.duration_minutes % 60
            if hours > 0:
                time_str = f"{hours}小时{mins}分钟" if mins > 0 else f"{hours}小时"
            else:
                time_str = f"{mins}分钟"
            highlights.append(f"{prefix}停留{time_str}")

        if seg.photos:
            highlights.append(f"{prefix}拍了{len(seg.photos)}张照片")

        if seg.expenses:
            total = sum(e.amount for e in seg.expenses)
            highlights.append(f"{prefix}消费¥{total:.0f}")

        if seg.favorites:
            fav_reasons = [f.reason for f in seg.favorites if f.reason]
            if fav_reasons:
                highlights.append(f"{prefix}推荐理由: {'; '.join(fav_reasons[:2])}")
            else:
                highlights.append(f"{prefix}标记为推荐地")

        if seg.handwritten:
            for h in seg.handwritten[:1]:
                content = h.content.strip()
                if len(content) > 30:
                    content = content[:30] + "..."
                highlights.append(f"{prefix}手记: {content}")

        return [self._apply_tone(h) for h in highlights]

    def _format_segment_body(self, segment: MergedSegment) -> str:
        parts = []

        checkin_notes = [c.notes for c in segment.checkins if c.notes]
        for note in checkin_notes:
            parts.append(self._apply_tone(note))

        photo_notes = [(p.time, p.note) for p in segment.photos if p.note]
        photo_notes.sort(key=lambda x: x[0] or "")
        for _, note in photo_notes:
            parts.append(f"📷 {self._apply_tone(note)}")

        for exp in segment.expenses:
            desc_parts = []
            if exp.category:
                desc_parts.append(f"[{exp.category}]")
            if exp.description:
                desc_parts.append(exp.description)
            desc_str = " ".join(desc_parts) if desc_parts else "消费"
            parts.append(f"💰 {self._apply_tone(desc_str)}: ¥{exp.amount:.0f}")

        for fav in segment.favorites:
            if fav.reason:
                parts.append(f"⭐ 收藏: {self._apply_tone(fav.reason)}")
            else:
                parts.append(f"⭐ 收藏此地")

        for hw in segment.handwritten:
            parts.append(f"✍️ {self._apply_tone(hw.content)}")

        return "\n\n".join(parts) if parts else "暂无更多记录"

    def _format_segments(self) -> List[Dict[str, Any]]:
        output = []
        for seg in self.result.segments:
            seg_dict = {
                "segment_id": seg.segment_id,
                "location": seg.location,
                "time_range": self._format_time_range(seg),
                "duration_minutes": seg.duration_minutes,
                "title": self._generate_segment_title(seg),
                "highlights": self._generate_segment_highlights(seg),
                "body": self._format_segment_body(seg),
                "stats": {
                    "checkins": len(seg.checkins),
                    "photos": len(seg.photos),
                    "expenses": len(seg.expenses),
                    "favorites": len(seg.favorites),
                    "handwritten": len(seg.handwritten)
                }
            }
            output.append(seg_dict)
        return output

    def _format_sensitive_materials(self) -> List[Dict[str, Any]]:
        output = []
        for sm in self.result.sensitive_materials:
            output.append({
                "material_id": sm.material_id,
                "material_type": sm.material_type.value,
                "reason": sm.reason,
                "description": sm.description,
                "type_label": MATERIAL_TYPE_LABELS.get(sm.material_type, sm.material_type.value)
            })
        return output

    def _generate_coverage_report(self) -> CoverageReport:
        recommended = self.style_cfg.get("recommended_min", {})
        items: List[CoverageItem] = []
        missing_categories: List[str] = []

        for mtype in MaterialType:
            stats = self.result.type_stats.get(mtype)
            total = stats.total if stats else 0
            used = stats.used if stats else 0
            rec_min = recommended.get(mtype, 0)
            sufficient = used >= rec_min
            label = MATERIAL_TYPE_LABELS.get(mtype, mtype.value)

            suggestion = ""
            if not sufficient and rec_min > 0:
                suggestion = f"建议补充至少{rec_min - used}条{label}"
                missing_categories.append(label)

            items.append(CoverageItem(
                material_type=mtype,
                total=total,
                used=used,
                recommended_min=rec_min,
                sufficient=sufficient,
                suggestion=suggestion
            ))

        style_specific = self.style_cfg.get("style_suggestions", [])

        return CoverageReport(
            items=items,
            missing_categories=missing_categories,
            style_specific_suggestions=style_specific
        )


def format_markdown(output: MemoirOutput) -> str:
    lines = []
    style_cfg = STYLE_CONFIG.get(output.share_style, STYLE_CONFIG[ShareStyle.GENERAL])

    lines.append(f"# {output.title}")
    lines.append("")
    lines.append(f"**日期**: {output.date}")
    lines.append(f"**分享风格**: {style_cfg['label']}")
    lines.append(f"**素材覆盖率**: {output.coverage_rate * 100:.1f}%")
    lines.append("")

    lines.append("## 📝 行程概览")
    lines.append("")
    lines.append(output.summary)
    lines.append("")

    if output.corrections:
        lines.append("## 🔧 自动修正")
        lines.append("")
        for c in output.corrections:
            lines.append(f"- {c}")
        lines.append("")

    if output.warnings:
        lines.append("## ⚠️ 注意事项")
        lines.append("")
        for w in output.warnings:
            lines.append(f"- {w}")
        lines.append("")

    lines.append("## 🗺️ 行程时间线")
    lines.append("")

    for i, seg in enumerate(output.segments, 1):
        lines.append(f"### {i}. {seg['title']}")
        lines.append("")
        lines.append(f"**地点**: {seg['location']}  ")
        lines.append(f"**时间**: {seg['time_range']}  ")
        if seg['duration_minutes'] > 0:
            hours = seg['duration_minutes'] // 60
            mins = seg['duration_minutes'] % 60
            if hours > 0:
                dur = f"{hours}小时{mins}分钟" if mins > 0 else f"{hours}小时"
            else:
                dur = f"{mins}分钟"
            lines.append(f"**时长**: {dur}  ")

        if seg['highlights']:
            lines.append("")
            lines.append("**亮点**:")
            for hl in seg['highlights']:
                lines.append(f"- {hl}")

        lines.append("")
        lines.append(seg['body'])
        lines.append("")

    if output.sensitive_materials:
        lines.append(f"## 🔒 {style_cfg['sensitive_label']}")
        lines.append("")
        lines.append(style_cfg['sensitive_intro'].format(count=len(output.sensitive_materials)) + "：")
        lines.append("")
        lines.append("| ID | 类型 | 原因 | 描述 |")
        lines.append("|---|---|---|---|")
        for sm in output.sensitive_materials:
            lines.append(
                f"| {sm['material_id']} | {sm.get('type_label', sm['material_type'])} | {sm['reason']} | {sm['description']} |"
            )
        lines.append("")

    lines.append("## 📊 素材覆盖率分析")
    lines.append("")
    lines.append("| 素材类型 | 总数 | 已使用 | 推荐最低值 | 状态 | 建议 |")
    lines.append("|---|---|---|---|---|---|")
    for item in output.coverage_report.items:
        label = MATERIAL_TYPE_LABELS.get(item.material_type, item.material_type.value)
        status = "✅ 充足" if item.sufficient else "⚠️ 不足"
        suggestion = item.suggestion or "-"
        lines.append(
            f"| {label} | {item.total} | {item.used} | {item.recommended_min} | {status} | {suggestion} |"
        )
    lines.append("")

    if output.coverage_report.missing_categories:
        lines.append("### 💡 素材不足提示")
        lines.append("")
        lines.append(f"以下素材类型数量未达到「{style_cfg['label']}」风格的推荐标准：")
        lines.append("")
        for cat in output.coverage_report.missing_categories:
            lines.append(f"- 🔸 {cat}")
        lines.append("")

    if output.coverage_report.style_specific_suggestions:
        lines.append("### 🎯 风格专属建议")
        lines.append("")
        for s in output.coverage_report.style_specific_suggestions:
            lines.append(f"- {s}")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append(f"*由 MemoirGen 杭州数字导游游记整理工具生成 · {style_cfg['label']}风格*")

    return "\n".join(lines)


def format_json(output: MemoirOutput, pretty: bool = True) -> str:
    data = {
        "title": output.title,
        "date": output.date,
        "share_style": output.share_style.value,
        "share_style_label": STYLE_CONFIG.get(output.share_style, STYLE_CONFIG[ShareStyle.GENERAL])["label"],
        "summary": output.summary,
        "coverage_rate": output.coverage_rate,
        "coverage_percentage": round(output.coverage_rate * 100, 1),
        "warnings": output.warnings,
        "corrections": output.corrections,
        "segments": output.segments,
        "sensitive_materials": output.sensitive_materials,
        "coverage_report": {
            "items": [
                {
                    "material_type": item.material_type.value,
                    "material_type_label": MATERIAL_TYPE_LABELS.get(item.material_type, item.material_type.value),
                    "total": item.total,
                    "used": item.used,
                    "recommended_min": item.recommended_min,
                    "sufficient": item.sufficient,
                    "suggestion": item.suggestion,
                }
                for item in output.coverage_report.items
            ],
            "missing_categories": output.coverage_report.missing_categories,
            "style_specific_suggestions": output.coverage_report.style_specific_suggestions,
        }
    }
    if pretty:
        return json.dumps(data, ensure_ascii=False, indent=2)
    return json.dumps(data, ensure_ascii=False)


CONFIRMATION_TYPE_LABELS: Dict[str, str] = {
    "privacy": "隐私确认",
    "duplicate": "重复素材确认",
    "ambiguous_content": "内容敏感性确认",
}

PRIORITY_LABELS: Dict[str, str] = {
    "high": "🔴 高",
    "medium": "🟡 中",
    "low": "🟢 低",
}


def format_recall_markdown(pkg: RecallPackage) -> str:
    lines: List[str] = []

    lines.append(f"# 📦 杭州游记回访素材包 · {pkg.date}")
    lines.append("")
    lines.append("> 本素材包从已生成游记、收藏景点、未使用照片和隐去素材中整理")
    lines.append("> 可作为下一次旅行回顾、二次分享和素材补拍的参考依据")
    lines.append("")
    lines.append(f"**素材总览**: 共 {pkg.total_materials} 条素材，其中隐去 {pkg.hidden_material_count} 条")
    lines.append("")

    lines.append("## 📝 回忆清单")
    lines.append("")
    if pkg.memory_items:
        lines.append("| 地点 | 时间 | 类型 | 情绪 | 回忆内容 | 可二次分享 |")
        lines.append("|---|---|---|---|---|---|")
        for m in pkg.memory_items:
            shareable = "✅" if m.re_shareable else "⚠️"
            content = m.content.replace("|", "\\|")
            if len(content) > 60:
                content = content[:60] + "..."
            lines.append(
                f"| {m.location} | {m.time_range} | {m.memory_type} | {m.emotion_hint} | {content} | {shareable} |"
            )
    else:
        lines.append("暂无可提取的回忆片段。")
    lines.append("")

    lines.append("## ⭐ 收藏景点回顾")
    lines.append("")
    if pkg.favorite_locations:
        lines.append("以下景点被标记为收藏，适合做二次攻略分享：")
        lines.append("")
        for i, loc in enumerate(pkg.favorite_locations, 1):
            lines.append(f"{i}. **{loc}**")
    else:
        lines.append("本次旅行没有标记收藏景点。")
    lines.append("")

    lines.append("## 📸 未使用照片清单")
    lines.append("")
    if pkg.unused_photos:
        lines.append(f"共发现 {len(pkg.unused_photos)} 张未编入游记的照片，按可复用价值排序：")
        lines.append("")
        lines.append("| 照片ID | 地点 | 时间 | 备注 | 未使用原因 | 复用价值 |")
        lines.append("|---|---|---|---|---|---|")
        for p in pkg.unused_photos:
            score_bar = "⭐" * p.reusability_score
            note = p.note.replace("|", "\\|")
            if len(note) > 40:
                note = note[:40] + "..."
            lines.append(
                f"| {p.photo_id} | {p.location} | {p.time} | {note} | {p.reason_unused} | {score_bar} ({p.reusability_score}/10) |"
            )
    else:
        lines.append("所有照片都已编入游记，暂无可复用的未使用照片。")
    lines.append("")

    lines.append("## 📢 可公开分享建议")
    lines.append("")
    if pkg.public_suggestions:
        for i, s in enumerate(pkg.public_suggestions, 1):
            risk_label = "低" if s.privacy_risk == "low" else ("中" if s.privacy_risk == "medium" else "高")
            lines.append(f"### {i}. {s.title}")
            lines.append("")
            lines.append(f"- **推荐理由**: {s.reason}")
            lines.append(f"- **适合平台**: {', '.join(s.recommended_platforms)}")
            lines.append(f"- **涉及地点**: {', '.join(s.related_locations)}")
            lines.append(f"- **隐私风险**: {risk_label}")
            lines.append(f"- **行动建议**: {s.action_suggestion}")
            lines.append("")
    else:
        lines.append("暂无可推荐的公开分享方案。")
    lines.append("")

    lines.append("## ✅ 需要游客确认的内容")
    lines.append("")
    if pkg.confirmation_items:
        lines.append("以下素材涉及隐私或内容敏感性，二次分享前请确认：")
        lines.append("")
        lines.append("| 类型 | 素材ID | 地点 | 内容摘要 | 确认原因 |")
        lines.append("|---|---|---|---|---|")
        for c in pkg.confirmation_items:
            type_label = CONFIRMATION_TYPE_LABELS.get(c.confirmation_type, c.confirmation_type)
            content = c.content_summary.replace("|", "\\|")
            if len(content) > 50:
                content = content[:50] + "..."
            mat_label = MATERIAL_TYPE_LABELS.get(c.material_type, c.material_type.value)
            lines.append(
                f"| {type_label}（{mat_label}） | {c.material_id} | {c.location or '-'} | {content} | {c.reason} |"
            )
    else:
        lines.append("所有素材均适合二次分享，无需额外确认。")
    lines.append("")

    lines.append("## 📷 素材补拍建议")
    lines.append("")
    if pkg.reshoot_suggestions:
        lines.append("以下地点记录有所缺失，建议下次补拍：")
        lines.append("")
        for i, r in enumerate(pkg.reshoot_suggestions, 1):
            priority = PRIORITY_LABELS.get(r.priority, r.priority)
            lines.append(f"### {i}. {r.location} — {r.missing_aspect} {priority}")
            lines.append("")
            lines.append(f"- **现状**: {r.reason}")
            lines.append(f"- **补拍建议**: {r.example_scene}")
            lines.append("")
    else:
        lines.append("素材覆盖完整，暂无补拍建议。")
    lines.append("")

    lines.append("---")
    lines.append("")
    lines.append(f"*由 MemoirGen 回访素材包生成 · 基于 {pkg.date} 杭州旅行数据*")

    return "\n".join(lines)


def format_recall_json(pkg: RecallPackage, pretty: bool = True) -> str:
    data = {
        "date": pkg.date,
        "summary": {
            "total_materials": pkg.total_materials,
            "hidden_material_count": pkg.hidden_material_count,
            "memory_item_count": len(pkg.memory_items),
            "unused_photo_count": len(pkg.unused_photos),
            "favorite_location_count": len(pkg.favorite_locations),
            "public_suggestion_count": len(pkg.public_suggestions),
            "confirmation_item_count": len(pkg.confirmation_items),
            "reshoot_suggestion_count": len(pkg.reshoot_suggestions),
        },
        "favorite_locations": pkg.favorite_locations,
        "memory_items": [
            {
                "location": m.location,
                "time_range": m.time_range,
                "memory_type": m.memory_type,
                "content": m.content,
                "source_segment_id": m.source_segment_id,
                "source_material_id": m.source_material_id,
                "emotion_hint": m.emotion_hint,
                "re_shareable": m.re_shareable,
            }
            for m in pkg.memory_items
        ],
        "unused_photos": [
            {
                "photo_id": p.photo_id,
                "location": p.location,
                "time": p.time,
                "note": p.note,
                "reason_unused": p.reason_unused,
                "reusability_score": p.reusability_score,
            }
            for p in pkg.unused_photos
        ],
        "public_suggestions": [
            {
                "title": s.title,
                "reason": s.reason,
                "recommended_platforms": s.recommended_platforms,
                "related_locations": s.related_locations,
                "privacy_risk": s.privacy_risk,
                "action_suggestion": s.action_suggestion,
            }
            for s in pkg.public_suggestions
        ],
        "confirmation_items": [
            {
                "content_summary": c.content_summary,
                "material_type": c.material_type.value,
                "material_type_label": MATERIAL_TYPE_LABELS.get(c.material_type, c.material_type.value),
                "material_id": c.material_id,
                "location": c.location,
                "confirmation_type": c.confirmation_type,
                "confirmation_type_label": CONFIRMATION_TYPE_LABELS.get(c.confirmation_type, c.confirmation_type),
                "reason": c.reason,
            }
            for c in pkg.confirmation_items
        ],
        "reshoot_suggestions": [
            {
                "location": r.location,
                "missing_aspect": r.missing_aspect,
                "reason": r.reason,
                "priority": r.priority,
                "priority_label": PRIORITY_LABELS.get(r.priority, r.priority),
                "example_scene": r.example_scene,
            }
            for r in pkg.reshoot_suggestions
        ],
    }
    if pretty:
        return json.dumps(data, ensure_ascii=False, indent=2)
    return json.dumps(data, ensure_ascii=False)
