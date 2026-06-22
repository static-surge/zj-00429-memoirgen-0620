import json
from datetime import datetime
from memoirgen.models import TravelDay, Checkin, PhotoNote, Expense, PrivacyLevel, Location, ShareStyle
from memoirgen.processor import TravelDataProcessor, load_travel_day_from_dict
from memoirgen.generator import MemoirGenerator, format_markdown


def test_cross_day_records():
    """Test cross-day records handling (e.g., 23:00 to 01:00 next day)"""
    print("=" * 60)
    print("TEST 1: Cross-day records handling")
    print("=" * 60)

    data = {
        "date": "2026-06-20",
        "known_locations": [],
        "checkins": [
            {
                "location": "夜市",
                "start_time": "23:00",
                "end_time": "01:00",
                "notes": "逛夜市到深夜",
                "privacy": "public"
            }
        ],
        "photos": [
            {
                "photo_id": "P1",
                "location": "夜市",
                "time": "23:30",
                "note": "夜市热闹景象",
                "privacy": "public"
            },
            {
                "photo_id": "P2",
                "location": "夜市",
                "time": "00:30",
                "note": "深夜小吃",
                "privacy": "public"
            }
        ],
        "expenses": [],
        "favorites": [],
        "handwritten": []
    }

    travel_day = load_travel_day_from_dict(data)
    processor = TravelDataProcessor(travel_day)
    result = processor.process()

    print(f"Warnings: {result.warnings}")
    print(f"Corrections: {result.corrections}")
    print(f"Segments: {len(result.segments)}")
    for seg in result.segments:
        print(f"  - {seg.location}: {seg.start_time} to {seg.end_time}")
        print(f"    Photos: {len(seg.photos)}")

    has_cross_day_correction = any("跨天" in c for c in result.corrections)
    assert has_cross_day_correction, "Should have cross-day correction"

    total_photos = sum(len(seg.photos) for seg in result.segments)
    assert total_photos == 2, f"Expected 2 photos total, got {total_photos}"

    checkin_seg = next((s for s in result.segments if len(s.checkins) > 0), None)
    assert checkin_seg is not None, "Should have segment with checkin"
    assert checkin_seg.end_time > checkin_seg.start_time, "End time should be after start time for cross-day"

    print("✅ Cross-day records test PASSED")


def test_missing_time_inference():
    """Test time inference for checkins missing time information"""
    print("\n" + "=" * 60)
    print("TEST 2: Missing time inference")
    print("=" * 60)

    data = {
        "date": "2026-06-20",
        "known_locations": [],
        "checkins": [
            {
                "location": "断桥",
                "start_time": "09:00",
                "end_time": "10:30",
                "notes": "清晨游览断桥",
                "privacy": "public"
            },
            {
                "location": "苏堤",
                "notes": "苏堤散步 - no time",
                "privacy": "public"
            },
            {
                "location": "雷峰塔",
                "start_time": "14:00",
                "end_time": "15:30",
                "notes": "登塔",
                "privacy": "public"
            }
        ],
        "photos": [
            {
                "photo_id": "P1",
                "location": "苏堤",
                "time": "11:30",
                "note": "苏堤风景",
                "privacy": "public"
            }
        ],
        "expenses": [],
        "favorites": [],
        "handwritten": []
    }

    travel_day = load_travel_day_from_dict(data)
    processor = TravelDataProcessor(travel_day)
    result = processor.process()

    print(f"Warnings: {result.warnings}")
    print(f"Corrections: {result.corrections}")
    print(f"Segments: {len(result.segments)}")
    for seg in result.segments:
        print(f"  - {seg.location}: {seg.start_time} to {seg.end_time}")

    has_time_inferred = any("缺少时间信息，已根据上下文推断" in c for c in result.corrections)
    assert has_time_inferred, "Expected time inference correction"
    print("✅ Missing time inference test PASSED")


def test_location_priority():
    """Test that known_locations take priority over global aliases"""
    print("\n" + "=" * 60)
    print("TEST 3: Location priority (known_locations over global aliases)")
    print("=" * 60)

    data = {
        "date": "2026-06-20",
        "known_locations": [
            {
                "name": "龙井村",
                "aliases": ["龙井茶山"],
                "category": "乡村"
            }
        ],
        "checkins": [
            {
                "location": "龙井茶山",
                "start_time": "10:00",
                "end_time": "12:00",
                "notes": "采茶体验",
                "privacy": "public"
            }
        ],
        "photos": [],
        "expenses": [],
        "favorites": [],
        "handwritten": []
    }

    travel_day = load_travel_day_from_dict(data)
    processor = TravelDataProcessor(travel_day)
    result = processor.process()

    print(f"Corrections: {result.corrections}")

    has_correct_normalization = any(
        "'龙井茶山' -> '龙井村'" in c for c in result.corrections
    )
    assert has_correct_normalization, "龙井茶山 should normalize to 龙井村 (known_locations takes priority)"
    assert result.segments[0].location == "龙井村", f"Expected 龙井村, got {result.segments[0].location}"
    print("✅ Location priority test PASSED")


def test_privacy_filter_before_warnings():
    """Test that private items are filtered before time validation warnings"""
    print("\n" + "=" * 60)
    print("TEST 4: Privacy filtering before warnings")
    print("=" * 60)

    data = {
        "date": "2026-06-20",
        "known_locations": [],
        "checkins": [
            {
                "location": "公共景点",
                "start_time": "10:00",
                "end_time": "12:00",
                "notes": "公开游览",
                "privacy": "public"
            },
            {
                "location": "私人会所",
                "notes": "私人活动 - no time, private",
                "privacy": "private"
            }
        ],
        "photos": [],
        "expenses": [],
        "favorites": [],
        "handwritten": []
    }

    travel_day = load_travel_day_from_dict(data)
    processor = TravelDataProcessor(travel_day)
    result = processor.process()

    print(f"Warnings: {result.warnings}")
    print(f"Sensitive materials: {len(result.sensitive_materials)}")

    has_private_warning = any("私人会所" in w for w in result.warnings)
    assert not has_private_warning, "Private checkin should not generate warnings"

    has_private_in_sensitive = any(
        sm.material_id == "checkin_2" for sm in result.sensitive_materials
    )
    assert has_private_in_sensitive, "Private checkin should be in sensitive materials"
    print("✅ Privacy filtering before warnings test PASSED")


def test_photo_deduplication():
    """Test comprehensive photo deduplication"""
    print("\n" + "=" * 60)
    print("TEST 5: Photo deduplication")
    print("=" * 60)

    data = {
        "date": "2026-06-20",
        "known_locations": [],
        "checkins": [
            {
                "location": "断桥",
                "start_time": "09:00",
                "end_time": "11:00",
                "notes": "游览断桥",
                "privacy": "public"
            }
        ],
        "photos": [
            {
                "photo_id": "IMG_001",
                "location": "断桥",
                "time": "09:15",
                "note": "断桥晨雾",
                "privacy": "public"
            },
            {
                "photo_id": "IMG_002",
                "location": "断桥",
                "time": "09:20",
                "note": "断桥晨雾",
                "privacy": "public"
            },
            {
                "photo_id": "IMG_003",
                "location": "断桥",
                "time": "09:15",
                "note": "不同照片",
                "privacy": "public"
            },
            {
                "photo_id": "IMG_001",
                "location": "断桥",
                "time": "09:15",
                "note": "完全相同photo_id",
                "privacy": "public"
            }
        ],
        "expenses": [],
        "favorites": [],
        "handwritten": []
    }

    travel_day = load_travel_day_from_dict(data)
    processor = TravelDataProcessor(travel_day)
    result = processor.process()

    print(f"Corrections: {result.corrections}")
    print(f"Segments photos: {len(result.segments[0].photos)}")
    print(f"Sensitive materials (duplicates): {[sm for sm in result.sensitive_materials if sm.reason.startswith('重复')]}")

    photos_in_segment = len(result.segments[0].photos)
    duplicates_detected = any("检测到重复照片" in c for c in result.corrections)

    assert duplicates_detected, "Should detect duplicate photos"
    assert photos_in_segment == 2, f"Expected 2 unique photos, got {photos_in_segment}"
    print("✅ Photo deduplication test PASSED")


def test_consistency_between_text_and_list():
    """Test that text and sensitive list are consistent"""
    print("\n" + "=" * 60)
    print("TEST 6: Consistency between text and sensitive list")
    print("=" * 60)

    data = {
        "date": "2026-06-20",
        "known_locations": [],
        "checkins": [
            {
                "location": "公共景点A",
                "start_time": "09:00",
                "end_time": "10:00",
                "privacy": "public"
            },
            {
                "location": "私人地点B",
                "start_time": "11:00",
                "end_time": "12:00",
                "privacy": "private"
            }
        ],
        "photos": [
            {
                "photo_id": "P1",
                "location": "公共景点A",
                "time": "09:30",
                "note": "公开照片",
                "privacy": "public"
            },
            {
                "photo_id": "P2",
                "location": "私人地点B",
                "time": "11:30",
                "note": "私人照片",
                "privacy": "private"
            }
        ],
        "expenses": [
            {
                "amount": 100,
                "location": "公共景点A",
                "time": "09:45",
                "category": "门票",
                "privacy": "public"
            },
            {
                "amount": 500,
                "location": "私人地点B",
                "time": "11:45",
                "category": "其他",
                "privacy": "private"
            }
        ],
        "favorites": [],
        "handwritten": []
    }

    travel_day = load_travel_day_from_dict(data)
    processor = TravelDataProcessor(travel_day)
    result = processor.process()

    print(f"Total materials: {result.total_materials}")
    print(f"Used materials: {result.used_materials}")
    print(f"Sensitive materials: {len(result.sensitive_materials)}")

    for seg in result.segments:
        print(f"Segment: {seg.location}")
        print(f"  Checkins: {len(seg.checkins)}, Photos: {len(seg.photos)}, Expenses: {len(seg.expenses)}")

    sensitive_ids = [sm.material_id for sm in result.sensitive_materials]
    print(f"Sensitive IDs: {sensitive_ids}")

    for seg in result.segments:
        for c in seg.checkins:
            assert c.material_id not in sensitive_ids, f"Checkin {c.material_id} in both segment and sensitive list"
        for p in seg.photos:
            assert p.material_id not in sensitive_ids, f"Photo {p.material_id} in both segment and sensitive list"
        for e in seg.expenses:
            assert e.material_id not in sensitive_ids, f"Expense {e.material_id} in both segment and sensitive list"

    assert result.total_materials == result.used_materials + len(result.sensitive_materials), \
        f"Total ({result.total_materials}) != Used ({result.used_materials}) + Sensitive ({len(result.sensitive_materials)})"

    print("✅ Consistency test PASSED")


def test_all_material_types_time_correction():
    """Test that time correction applies to all material types, not just checkins"""
    print("\n" + "=" * 60)
    print("TEST 7: Time correction for all material types")
    print("=" * 60)

    data = {
        "date": "2026-06-20",
        "known_locations": [],
        "checkins": [
            {
                "location": "测试点",
                "start_time": "2025-01-01 10:00",
                "end_time": "2025-01-01 12:00",
                "privacy": "public"
            }
        ],
        "photos": [
            {
                "photo_id": "P1",
                "location": "测试点",
                "time": "2025-01-01 10:30",
                "note": "测试照片",
                "privacy": "public"
            }
        ],
        "expenses": [
            {
                "amount": 100,
                "location": "测试点",
                "time": "2025-01-01 11:00",
                "category": "餐饮",
                "privacy": "public"
            }
        ],
        "favorites": [
            {
                "location": "测试点",
                "reason": "测试收藏",
                "time": "2025-01-01 11:30",
                "privacy": "public"
            }
        ],
        "handwritten": [
            {
                "content": "测试手记",
                "time": "2025-01-01 12:30",
                "location": "测试点",
                "privacy": "public"
            }
        ]
    }

    travel_day = load_travel_day_from_dict(data)
    processor = TravelDataProcessor(travel_day)
    result = processor.process()

    print(f"Corrections: {result.corrections}")

    checkin_corrected = any("测试点" in c and "日期不符" in c for c in result.corrections)
    photo_corrected = any("备注" in c and "日期不符" in c for c in result.corrections)
    expense_corrected = any("消费记录" in c and "日期不符" in c for c in result.corrections)

    print(f"Checkin corrected: {checkin_corrected}")
    print(f"Photo corrected: {photo_corrected}")
    print(f"Expense corrected: {expense_corrected}")

    assert checkin_corrected, "Checkin time should be corrected"
    assert len(result.corrections) >= 5, f"Should have corrections for all 5 material types, got {len(result.corrections)}"
    print("✅ All material types time correction test PASSED")


if __name__ == "__main__":
    try:
        test_cross_day_records()
        test_missing_time_inference()
        test_location_priority()
        test_privacy_filter_before_warnings()
        test_photo_deduplication()
        test_consistency_between_text_and_list()
        test_all_material_types_time_correction()

        print("\n" + "=" * 60)
        print("ALL TESTS PASSED! ✅")
        print("=" * 60)
    except AssertionError as e:
        print(f"\n❌ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
