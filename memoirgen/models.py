from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum


class PrivacyLevel(str, Enum):
    PUBLIC = "public"
    PRIVATE = "private"
    SENSITIVE = "sensitive"


class MaterialType(str, Enum):
    CHECKIN = "checkin"
    PHOTO = "photo"
    EXPENSE = "expense"
    FAVORITE = "favorite"
    HANDWRITTEN = "handwritten"


class ShareStyle(str, Enum):
    GENERAL = "general"
    FAMILY_TOUR = "family_tour"
    FOOD_TOUR = "food_tour"
    CITY_WALK = "city_walk"


@dataclass
class CoverageItem:
    material_type: MaterialType
    total: int
    used: int
    recommended_min: int
    sufficient: bool
    suggestion: str = ""


@dataclass
class CoverageReport:
    items: List[CoverageItem]
    missing_categories: List[str]
    style_specific_suggestions: List[str]


@dataclass
class MaterialTypeStats:
    material_type: MaterialType
    total: int
    used: int
    sensitive: int


@dataclass
class Location:
    name: str
    aliases: List[str] = field(default_factory=list)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    category: Optional[str] = None

    def matches(self, query: str) -> bool:
        query = query.strip().lower()
        if query == self.name.lower():
            return True
        return any(query == alias.lower() for alias in self.aliases)


@dataclass
class Checkin:
    location: str
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    duration_minutes: Optional[int] = None
    privacy: PrivacyLevel = PrivacyLevel.PUBLIC
    notes: Optional[str] = None
    material_id: str = ""

    def get_start_dt(self, reference_date: Optional[datetime] = None) -> Optional[datetime]:
        if self.start_time:
            return self._parse_time(self.start_time, reference_date)
        return None

    def get_end_dt(self, reference_date: Optional[datetime] = None) -> Optional[datetime]:
        if self.end_time:
            return self._parse_time(self.end_time, reference_date)
        return None

    @staticmethod
    def _parse_time(time_str: str, reference_date: Optional[datetime] = None) -> Optional[datetime]:
        formats = [
            "%Y-%m-%d %H:%M",
            "%Y-%m-%d %H:%M:%S",
            "%Y/%m/%d %H:%M",
            "%Y/%m/%d %H:%M:%S",
            "%H:%M",
            "%H:%M:%S",
        ]
        for fmt in formats:
            try:
                dt = datetime.strptime(time_str, fmt)
                if dt.year == 1900:
                    if reference_date:
                        dt = dt.replace(
                            year=reference_date.year,
                            month=reference_date.month,
                            day=reference_date.day
                        )
                    else:
                        today = datetime.now().date()
                        dt = dt.replace(year=today.year, month=today.month, day=today.day)
                return dt
            except ValueError:
                continue
        return None


@dataclass
class PhotoNote:
    photo_id: str
    location: Optional[str] = None
    time: Optional[str] = None
    note: str = ""
    privacy: PrivacyLevel = PrivacyLevel.PUBLIC
    material_id: str = ""

    def get_time_dt(self, reference_date: Optional[datetime] = None) -> Optional[datetime]:
        if self.time:
            return Checkin._parse_time(self.time, reference_date)
        return None


@dataclass
class Expense:
    amount: float
    currency: str = "CNY"
    location: Optional[str] = None
    time: Optional[str] = None
    category: Optional[str] = None
    description: Optional[str] = None
    privacy: PrivacyLevel = PrivacyLevel.PUBLIC
    material_id: str = ""

    def get_time_dt(self, reference_date: Optional[datetime] = None) -> Optional[datetime]:
        if self.time:
            return Checkin._parse_time(self.time, reference_date)
        return None


@dataclass
class Favorite:
    location: str
    reason: Optional[str] = None
    time: Optional[str] = None
    privacy: PrivacyLevel = PrivacyLevel.PUBLIC
    material_id: str = ""

    def get_time_dt(self, reference_date: Optional[datetime] = None) -> Optional[datetime]:
        if self.time:
            return Checkin._parse_time(self.time, reference_date)
        return None


@dataclass
class HandwrittenNote:
    content: str
    time: Optional[str] = None
    location: Optional[str] = None
    privacy: PrivacyLevel = PrivacyLevel.PUBLIC
    material_id: str = ""

    def get_time_dt(self, reference_date: Optional[datetime] = None) -> Optional[datetime]:
        if self.time:
            return Checkin._parse_time(self.time, reference_date)
        return None


@dataclass
class TravelDay:
    date: str
    checkins: List[Checkin] = field(default_factory=list)
    photos: List[PhotoNote] = field(default_factory=list)
    expenses: List[Expense] = field(default_factory=list)
    favorites: List[Favorite] = field(default_factory=list)
    handwritten: List[HandwrittenNote] = field(default_factory=list)
    known_locations: List[Location] = field(default_factory=list)


@dataclass
class MergedSegment:
    segment_id: str
    location: str
    start_time: Optional[datetime]
    end_time: Optional[datetime]
    duration_minutes: int
    checkins: List[Checkin] = field(default_factory=list)
    photos: List[PhotoNote] = field(default_factory=list)
    expenses: List[Expense] = field(default_factory=list)
    favorites: List[Favorite] = field(default_factory=list)
    handwritten: List[HandwrittenNote] = field(default_factory=list)
    title: str = ""
    highlights: List[str] = field(default_factory=list)


@dataclass
class SensitiveMaterial:
    material_type: MaterialType
    material_id: str
    reason: str
    description: str


@dataclass
class ProcessResult:
    segments: List[MergedSegment]
    sensitive_materials: List[SensitiveMaterial]
    total_materials: int
    used_materials: int
    type_stats: Dict[MaterialType, MaterialTypeStats]
    warnings: List[str]
    corrections: List[str]


@dataclass
class MemoryItem:
    location: str
    time_range: str
    memory_type: str
    content: str
    source_segment_id: str = ""
    source_material_id: str = ""
    emotion_hint: str = ""
    re_shareable: bool = True


@dataclass
class PublicShareSuggestion:
    title: str
    reason: str
    recommended_platforms: List[str]
    related_locations: List[str]
    privacy_risk: str = "low"
    action_suggestion: str = ""


@dataclass
class ConfirmationItem:
    content_summary: str
    material_type: MaterialType
    material_id: str
    location: str = ""
    confirmation_type: str = "privacy"
    reason: str = ""


@dataclass
class ReshootSuggestion:
    location: str
    missing_aspect: str
    reason: str
    priority: str = "medium"
    example_scene: str = ""


@dataclass
class UnusedPhoto:
    photo_id: str
    location: str
    time: str
    note: str
    reason_unused: str
    reusability_score: int = 0


@dataclass
class RecallPackage:
    date: str
    memory_items: List[MemoryItem]
    public_suggestions: List[PublicShareSuggestion]
    confirmation_items: List[ConfirmationItem]
    reshoot_suggestions: List[ReshootSuggestion]
    unused_photos: List[UnusedPhoto]
    favorite_locations: List[str]
    hidden_material_count: int
    total_materials: int


@dataclass
class MemoirOutput:
    title: str
    date: str
    summary: str
    share_style: ShareStyle
    segments: List[Dict[str, Any]]
    sensitive_materials: List[Dict[str, Any]]
    coverage_rate: float
    coverage_report: CoverageReport
    warnings: List[str]
    corrections: List[str]
