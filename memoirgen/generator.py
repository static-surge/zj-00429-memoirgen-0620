import json
from typing import List, Dict, Any
from datetime import datetime

from .models import (
    ProcessResult, MergedSegment, MemoirOutput, SensitiveMaterial,
    MaterialType
)


class MemoirGenerator:
    def __init__(self, process_result: ProcessResult, date: str):
        self.result = process_result
        self.date = date

    def generate(self) -> MemoirOutput:
        title = self._generate_title()
        summary = self._generate_summary()
        segments_output = self._format_segments()
        sensitive_output = self._format_sensitive_materials()

        coverage_rate = 0.0
        if self.result.total_materials > 0:
            coverage_rate = self.result.used_materials / self.result.total_materials

        return MemoirOutput(
            title=title,
            date=self.date,
            summary=summary,
            segments=segments_output,
            sensitive_materials=sensitive_output,
            coverage_rate=coverage_rate,
            warnings=self.result.warnings,
            corrections=self.result.corrections
        )

    def _generate_title(self) -> str:
        segments = self.result.segments
        if not segments:
            return f"杭州一日游 {self.date}"

        locations = [s.location for s in segments if s.location and s.location != "未分类"]
        unique_locations = list(dict.fromkeys(locations))

        if len(unique_locations) >= 3:
            main_locs = "、".join(unique_locations[:3])
            return f"杭州{self.date}游记：{main_locs}等{len(unique_locations)}处打卡"
        elif len(unique_locations) == 2:
            return f"杭州{self.date}游记：{unique_locations[0]}与{unique_locations[1]}"
        elif len(unique_locations) == 1:
            return f"杭州{self.date}游记：{unique_locations[0]}一日游"
        else:
            return f"杭州{self.date}游记"

    def _generate_summary(self) -> str:
        segments = self.result.segments
        if not segments:
            return "这是一次没有记录的杭州之行。"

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
        parts.append(f"今日共打卡{locations_count}个景点")
        if time_str:
            parts.append(f"累计游览{time_str}")
        if total_photos > 0:
            parts.append(f"拍摄{total_photos}张照片")
        if total_expenses > 0:
            parts.append(f"总消费¥{total_expenses:.0f}")

        return "，".join(parts) + "。"

    def _format_time_range(self, segment: MergedSegment) -> str:
        if segment.start_time and segment.end_time:
            return f"{segment.start_time.strftime('%H:%M')} - {segment.end_time.strftime('%H:%M')}"
        elif segment.start_time:
            return f"{segment.start_time.strftime('%H:%M')}"
        return "时间未记录"

    def _format_segment_body(self, segment: MergedSegment) -> str:
        parts = []

        checkin_notes = [c.notes for c in segment.checkins if c.notes]
        for note in checkin_notes:
            parts.append(note)

        photo_notes = [(p.time, p.note) for p in segment.photos if p.note]
        photo_notes.sort(key=lambda x: x[0] or "")
        for _, note in photo_notes:
            parts.append(f"📷 {note}")

        for exp in segment.expenses:
            desc_parts = []
            if exp.category:
                desc_parts.append(f"[{exp.category}]")
            if exp.description:
                desc_parts.append(exp.description)
            desc_str = " ".join(desc_parts) if desc_parts else "消费"
            parts.append(f"💰 {desc_str}: ¥{exp.amount:.0f}")

        for fav in segment.favorites:
            if fav.reason:
                parts.append(f"⭐ 收藏: {fav.reason}")
            else:
                parts.append(f"⭐ 收藏此地")

        for hw in segment.handwritten:
            parts.append(f"✍️ {hw.content}")

        return "\n\n".join(parts) if parts else "暂无更多记录"

    def _format_segments(self) -> List[Dict[str, Any]]:
        output = []
        for seg in self.result.segments:
            seg_dict = {
                "segment_id": seg.segment_id,
                "location": seg.location,
                "time_range": self._format_time_range(seg),
                "duration_minutes": seg.duration_minutes,
                "title": seg.title,
                "highlights": seg.highlights,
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
                "description": sm.description
            })
        return output


def format_markdown(output: MemoirOutput) -> str:
    lines = []

    lines.append(f"# {output.title}")
    lines.append("")
    lines.append(f"**日期**: {output.date}")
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
        lines.append("## 🔒 已隐去的敏感素材")
        lines.append("")
        lines.append(f"共 {len(output.sensitive_materials)} 项素材因隐私设置或重复被隐去：")
        lines.append("")
        lines.append("| ID | 类型 | 原因 | 描述 |")
        lines.append("|---|---|---|---|")
        for sm in output.sensitive_materials:
            lines.append(
                f"| {sm['material_id']} | {sm['material_type']} | {sm['reason']} | {sm['description']} |"
            )
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append(f"*由 MemoirGen 杭州数字导游游记整理工具生成*")

    return "\n".join(lines)


def format_json(output: MemoirOutput, pretty: bool = True) -> str:
    data = {
        "title": output.title,
        "date": output.date,
        "summary": output.summary,
        "coverage_rate": output.coverage_rate,
        "coverage_percentage": round(output.coverage_rate * 100, 1),
        "warnings": output.warnings,
        "corrections": output.corrections,
        "segments": output.segments,
        "sensitive_materials": output.sensitive_materials
    }
    if pretty:
        return json.dumps(data, ensure_ascii=False, indent=2)
    return json.dumps(data, ensure_ascii=False)
