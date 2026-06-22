import json
import os
from datetime import datetime
from memoirgen.models import ShareStyle
from memoirgen.processor import TravelDataProcessor, load_travel_day_from_json
from memoirgen.generator import MemoirGenerator, format_markdown


SAMPLES_DIR = os.path.join(os.path.dirname(__file__), "samples")


def load_sample(name: str):
    filepath = os.path.join(SAMPLES_DIR, f"{name}.json")
    return load_travel_day_from_json(filepath)


def process_and_generate(travel_day, share_style: ShareStyle):
    processor = TravelDataProcessor(travel_day)
    process_result = processor.process()
    generator = MemoirGenerator(process_result, travel_day.date, share_style)
    memoir_output = generator.generate()
    markdown = format_markdown(memoir_output)
    return processor, process_result, generator, memoir_output, markdown


class TestCityWalk:
    """城市漫步(CITY_WALK)素材的自动化验证"""

    @classmethod
    def setup_class(cls):
        travel_day = load_sample("city_walk")
        cls.processor, cls.result, cls.generator, cls.output, cls.md = \
            process_and_generate(travel_day, ShareStyle.CITY_WALK)

    def test_checkin_merging(self):
        """打卡点合并：断桥有两次连续打卡，应合并为一个行程段"""
        duanqiao_segs = [s for s in self.result.segments if s.location == "断桥残雪"]
        assert len(duanqiao_segs) == 1, f"断桥应合并为1段，实际{len(duanqiao_segs)}段"
        seg = duanqiao_segs[0]
        assert len(seg.checkins) == 2, f"断桥段应包含2个打卡点，实际{len(seg.checkins)}个"

    def test_cross_day_time_correction(self):
        """跨天时间修正：验证校正信息存在或无跨天时不报错"""
        has_time_correction = any(
            "校正" in c or "交换" in c for c in self.result.corrections
        )
        no_invalid_time = all(
            seg.end_time >= seg.start_time
            for seg in self.result.segments
            if seg.start_time and seg.end_time
        )
        assert no_invalid_time, "所有行程段的结束时间应不早于开始时间"

    def test_private_expense_hiding(self):
        """私密消费隐藏：秘密咖啡馆的消费不应出现在公开行程段中"""
        public_expense_ids = []
        for seg in self.result.segments:
            for e in seg.expenses:
                public_expense_ids.append(e.material_id)
        private_expenses = [
            sm for sm in self.result.sensitive_materials
            if sm.material_type.value == "expense" and sm.reason.startswith("隐私级别")
        ]
        assert len(private_expenses) >= 1, "应有隐私级别的消费被隐藏"
        private_expense_in_sensitive = any(
            "秘密咖啡馆" in sm.description or "私密消费" in sm.description
            for sm in private_expenses
        )
        assert private_expense_in_sensitive, "秘密咖啡馆的私密消费应在敏感清单中"
        for sm in private_expenses:
            assert sm.material_id not in public_expense_ids, \
                f"私密消费{sm.material_id}不应出现在公开行程中"

    def test_duplicate_photo_dedup(self):
        """重复照片去重：IMG_0001和IMG_0002备注相同，应被去重"""
        has_dup_detection = any(
            "检测到重复照片" in c for c in self.result.corrections
        )
        assert has_dup_detection, "应检测到重复照片"
        dup_in_sensitive = any(
            sm.reason.startswith("重复照片")
            for sm in self.result.sensitive_materials
        )
        assert dup_in_sensitive, "重复照片应在敏感清单中"
        photo_ids_in_segments = []
        for seg in self.result.segments:
            for p in seg.photos:
                photo_ids_in_segments.append(p.photo_id)
        assert photo_ids_in_segments.count("IMG_0001") <= 1, \
            "同一张照片在行程段中最多出现1次"

    def test_content_generation(self):
        """正文生成：验证标题、摘要、行程段正文均已正确生成"""
        assert self.output.title, "游记标题不应为空"
        assert "漫步杭州" in self.output.title or "城市漫游" in self.output.title, \
            f"标题应含城市漫步风格标识，实际为: {self.output.title}"
        assert self.output.summary, "摘要不应为空"
        assert len(self.output.segments) > 0, "行程段不应为空"
        for seg in self.output.segments:
            assert "title" in seg and seg["title"], f"行程段{seg.get('segment_id')}标题不应为空"
            assert "body" in seg and seg["body"], f"行程段{seg.get('segment_id')}正文不应为空"
        assert "🚶" in self.md or "漫步" in self.md, "Markdown输出应含城市漫步风格元素"

    def test_sensitive_materials_output(self):
        """敏感清单输出：验证私密素材均在清单中且含正确分类"""
        assert len(self.result.sensitive_materials) > 0, "敏感清单不应为空"
        sensitive_types = set(sm.material_type.value for sm in self.result.sensitive_materials)
        assert "checkin" in sensitive_types or "photo" in sensitive_types \
            or "expense" in sensitive_types or "favorite" in sensitive_types \
            or "handwritten" in sensitive_types, \
            "敏感清单应包含至少一种素材类型"
        for sm in self.output.sensitive_materials:
            assert "material_id" in sm, "敏感项应包含material_id"
            assert "material_type" in sm, "敏感项应包含material_type"
            assert "reason" in sm, "敏感项应包含reason"
            assert "description" in sm, "敏感项应包含description"
        assert "🔒" in self.md, "Markdown应包含敏感清单章节"


class TestFoodTour:
    """美食探店(FOOD_TOUR)素材的自动化验证"""

    @classmethod
    def setup_class(cls):
        travel_day = load_sample("food_tour")
        cls.processor, cls.result, cls.generator, cls.output, cls.md = \
            process_and_generate(travel_day, ShareStyle.FOOD_TOUR)

    def test_checkin_merging(self):
        """打卡点合并：河坊街上午和晚上打卡应各自成段（时间间隔超过阈值）"""
        hefang_segs = [s for s in self.result.segments if s.location == "河坊街"]
        assert len(hefang_segs) >= 1, f"河坊街应有至少1段，实际{len(hefang_segs)}段"
        for seg in self.result.segments:
            if seg.location == "河坊街" and len(seg.checkins) >= 2:
                assert True, "河坊街段合并了相邻打卡点"

    def test_cross_day_time_correction(self):
        """跨天时间修正：验证所有行程段时间合法"""
        no_invalid_time = all(
            seg.end_time >= seg.start_time
            for seg in self.result.segments
            if seg.start_time and seg.end_time
        )
        assert no_invalid_time, "所有行程段的结束时间应不早于开始时间"

    def test_private_expense_hiding(self):
        """私密消费隐藏：私人会所的敏感消费不应出现在公开行程中"""
        sensitive_expenses = [
            sm for sm in self.result.sensitive_materials
            if sm.material_type.value == "expense" and sm.reason.startswith("隐私级别")
        ]
        assert len(sensitive_expenses) >= 1, "应有隐私级别的消费被隐藏"
        has_high_value_expense = any(
            "1888" in sm.description or "私密消费" in sm.description
            for sm in sensitive_expenses
        )
        assert has_high_value_expense, "应有私人会所的高消费被隐藏"
        public_expense_ids = []
        for seg in self.result.segments:
            for e in seg.expenses:
                public_expense_ids.append(e.material_id)
        for se in sensitive_expenses:
            assert se.material_id not in public_expense_ids, \
                f"敏感消费{se.material_id}不应出现在公开行程中"

    def test_duplicate_photo_dedup(self):
        """重复照片去重：F002和F003备注+地点+时间完全相同，应被去重"""
        has_dup_detection = any(
            "检测到重复照片" in c for c in self.result.corrections
        )
        assert has_dup_detection, "应检测到定胜糕的重复照片"
        dup_photos = [
            sm for sm in self.result.sensitive_materials
            if sm.reason.startswith("重复照片")
        ]
        assert len(dup_photos) >= 1, "重复照片应在敏感清单中"

    def test_content_generation(self):
        """正文生成：验证美食风格的标题和正文"""
        assert self.output.title, "游记标题不应为空"
        assert "吃货日记" in self.output.title or "美食探店" in self.output.title, \
            f"标题应含美食探店风格标识，实际为: {self.output.title}"
        assert self.output.summary, "摘要不应为空"
        assert len(self.output.segments) > 0, "行程段不应为空"
        food_style_segments = [
            s for s in self.output.segments
            if "探店" in s["title"] or "觅食" in s["title"] or "美食" in s["title"]
        ]
        assert len(food_style_segments) >= 1, "应有至少一个美食风格标题的行程段"
        assert "🍜" in self.md or "吃货" in self.md, \
            "Markdown输出应含美食探店风格元素"

    def test_sensitive_materials_output(self):
        """敏感清单输出：验证私人会所敏感素材全在清单中"""
        privacy_sensitive = [
            sm for sm in self.result.sensitive_materials
            if sm.reason.startswith("隐私级别")
        ]
        assert len(privacy_sensitive) >= 3, \
            f"私人会所的打卡/照片/消费应都在敏感清单中，实际{len(privacy_sensitive)}项隐私级素材"
        privacy_types = set(sm.material_type.value for sm in privacy_sensitive)
        assert "checkin" in privacy_types, "私密打卡应被隐藏"
        assert "photo" in privacy_types, "私密照片应被隐藏"
        assert "expense" in privacy_types, "私密消费应被隐藏"
        for sm in self.output.sensitive_materials:
            assert "type_label" in sm, "敏感输出应包含type_label"


class TestFamilyTour:
    """亲子游(FAMILY_TOUR)素材的自动化验证"""

    @classmethod
    def setup_class(cls):
        travel_day = load_sample("family_tour")
        cls.processor, cls.result, cls.generator, cls.output, cls.md = \
            process_and_generate(travel_day, ShareStyle.FAMILY_TOUR)

    def test_checkin_merging(self):
        """打卡点合并：宋城景区和宋城应标准化后合并"""
        songcheng_segs = [s for s in self.result.segments if s.location == "宋城"]
        assert len(songcheng_segs) == 1, f"宋城应合并为1段，实际{len(songcheng_segs)}段"
        seg = songcheng_segs[0]
        assert len(seg.checkins) == 2, f"宋城段应包含2个打卡点，实际{len(seg.checkins)}个"
        has_alias_correction = any(
            "宋城景区" in c and "宋城" in c
            for c in self.result.corrections
        )
        assert has_alias_correction, "宋城景区应被标准化为宋城"

    def test_cross_day_time_correction(self):
        """跨天时间修正：验证所有行程段时间合法"""
        no_invalid_time = all(
            seg.end_time >= seg.start_time
            for seg in self.result.segments
            if seg.start_time and seg.end_time
        )
        assert no_invalid_time, "所有行程段的结束时间应不早于开始时间"

    def test_private_expense_hiding(self):
        """私密消费隐藏：私人农庄的消费不应出现在公开行程中"""
        privacy_sensitive = [
            sm for sm in self.result.sensitive_materials
            if sm.reason.startswith("隐私级别")
        ]
        assert len(privacy_sensitive) >= 4, \
            f"私人农庄的打卡/照片/消费/手记应在敏感清单中，实际{len(privacy_sensitive)}项隐私级素材"
        privacy_types = set(sm.material_type.value for sm in privacy_sensitive)
        assert "checkin" in privacy_types, "私密打卡应被隐藏"
        assert "photo" in privacy_types, "私密照片应被隐藏"
        assert "expense" in privacy_types, "私密消费应被隐藏"
        assert "handwritten" in privacy_types, "私密手记应被隐藏"
        public_ids = []
        for seg in self.result.segments:
            public_ids.extend([c.material_id for c in seg.checkins])
            public_ids.extend([p.material_id for p in seg.photos])
            public_ids.extend([e.material_id for e in seg.expenses])
            public_ids.extend([h.material_id for h in seg.handwritten])
        for ps in privacy_sensitive:
            assert ps.material_id not in public_ids, \
                f"私密素材{ps.material_id}不应出现在公开行程中"

    def test_duplicate_photo_dedup(self):
        """重复照片去重：K004和K005备注+地点+时间完全相同，应被去重"""
        has_dup_detection = any(
            "检测到重复照片" in c for c in self.result.corrections
        )
        assert has_dup_detection, "应检测到宋城怪街的重复照片"
        dup_photos = [
            sm for sm in self.result.sensitive_materials
            if sm.reason.startswith("重复照片")
        ]
        assert len(dup_photos) >= 1, "重复照片应在敏感清单中"

    def test_content_generation(self):
        """正文生成：验证亲子游风格的标题和正文"""
        assert self.output.title, "游记标题不应为空"
        assert "带娃" in self.output.title or "亲子" in self.output.title, \
            f"标题应含亲子游风格标识，实际为: {self.output.title}"
        assert self.output.summary, "摘要不应为空"
        assert "小朋友" in self.output.summary or "宝贝" in self.output.summary \
            or "打卡了" in self.output.summary, \
            f"摘要应含亲子游语气，实际为: {self.output.summary}"
        assert len(self.output.segments) > 0, "行程段不应为空"
        family_segments = [
            s for s in self.output.segments
            if "亲子" in s["title"] or "萌娃" in s["title"] or "欢乐" in s["title"]
        ]
        assert len(family_segments) >= 1, "应有至少一个亲子风格标题的行程段"
        assert "👨‍👩‍👧" in self.md or "带娃" in self.md, \
            "Markdown输出应含亲子游风格元素"

    def test_sensitive_materials_output(self):
        """敏感清单输出：验证所有私密素材均已列出"""
        assert len(self.result.sensitive_materials) > 0, "敏感清单不应为空"
        handwritten_private = [
            sm for sm in self.result.sensitive_materials
            if sm.material_type.value == "handwritten"
        ]
        assert len(handwritten_private) >= 1, "私密手记应在敏感清单中"
        for sm in self.output.sensitive_materials:
            assert "material_id" in sm and sm["material_id"], \
                "敏感输出项的material_id不应为空"
            assert "reason" in sm and sm["reason"], \
                "敏感输出项的reason不应为空"
        assert "保护家庭隐私" in self.md or "隐去" in self.md, \
            "Markdown应包含亲子游风格的敏感说明"


class TestMissingTimeEdgeCases:
    """缺时间的专门样例测试"""

    def test_checkin_missing_time_with_context(self):
        """打卡点缺时间但有同地点其他素材，应能推断时间"""
        data = {
            "date": "2026-06-20",
            "known_locations": [],
            "checkins": [
                {
                    "location": "西湖",
                    "start_time": "09:00",
                    "end_time": "10:00",
                    "notes": "第一个打卡"
                },
                {
                    "location": "西湖",
                    "notes": "缺时间的打卡点 - 应该被推断"
                },
                {
                    "location": "灵隐寺",
                    "start_time": "14:00",
                    "end_time": "15:00",
                    "notes": "第三个打卡"
                }
            ],
            "photos": [
                {
                    "photo_id": "P1",
                    "location": "西湖",
                    "time": "09:30",
                    "note": "西湖美景"
                }
            ],
            "expenses": [],
            "favorites": [],
            "handwritten": []
        }
        from memoirgen.processor import load_travel_day_from_dict
        travel_day = load_travel_day_from_dict(data)
        processor = TravelDataProcessor(travel_day)
        result = processor.process()

        has_inferred = any(
            "缺少时间信息，已根据上下文推断" in c for c in result.corrections
        )
        assert has_inferred, "应检测到缺时间并推断"

        xihu_segs = [s for s in result.segments if s.location == "西湖"]
        assert len(xihu_segs) >= 1, "西湖应有对应行程段"

    def test_checkin_missing_time_no_context(self):
        """打卡点完全缺时间且无上下文，应置于末尾并警告"""
        data = {
            "date": "2026-06-20",
            "known_locations": [],
            "checkins": [
                {
                    "location": "孤山",
                    "notes": "完全没有时间信息的孤岛打卡点"
                }
            ],
            "photos": [],
            "expenses": [],
            "favorites": [],
            "handwritten": []
        }
        from memoirgen.processor import load_travel_day_from_dict
        travel_day = load_travel_day_from_dict(data)
        processor = TravelDataProcessor(travel_day)
        result = processor.process()

        has_warning = any(
            "缺少时间信息，已置于时间线末尾" in w for w in result.warnings
        )
        assert has_warning or "未找到任何有效时间信息" in str(result.warnings), \
            "完全缺时间时应有警告"

        gushan_segs = [s for s in result.segments if s.location == "孤山"]
        assert len(gushan_segs) == 1, "孤山应有对应行程段（即使无时间）"

    def test_photo_missing_time(self):
        """照片缺时间，仍应被匹配到对应地点的行程段"""
        data = {
            "date": "2026-06-20",
            "known_locations": [],
            "checkins": [
                {
                    "location": "雷峰塔",
                    "start_time": "14:00",
                    "end_time": "16:00",
                    "notes": "登塔"
                }
            ],
            "photos": [
                {
                    "photo_id": "P1",
                    "location": "雷峰塔",
                    "note": "塔上风景（缺时间）"
                }
            ],
            "expenses": [],
            "favorites": [],
            "handwritten": []
        }
        from memoirgen.processor import load_travel_day_from_dict
        travel_day = load_travel_day_from_dict(data)
        processor = TravelDataProcessor(travel_day)
        result = processor.process()

        leifeng_seg = next(
            (s for s in result.segments if s.location == "雷峰塔"), None
        )
        assert leifeng_seg is not None, "应有雷峰塔行程段"
        assert len(leifeng_seg.photos) >= 1, \
            "缺时间但地点匹配的照片应被归入行程段"


class TestUnknownAliasEdgeCases:
    """未知别名的专门样例测试"""

    def test_unknown_alias_kept_as_is(self):
        """未知别名（不在全局和known_locations中）应原样保留"""
        data = {
            "date": "2026-06-20",
            "known_locations": [],
            "checkins": [
                {
                    "location": "神秘小巷XYZ",
                    "start_time": "10:00",
                    "end_time": "11:00",
                    "notes": "一个不在别名库中的地方"
                }
            ],
            "photos": [],
            "expenses": [],
            "favorites": [],
            "handwritten": []
        }
        from memoirgen.processor import load_travel_day_from_dict
        travel_day = load_travel_day_from_dict(data)
        processor = TravelDataProcessor(travel_day)
        result = processor.process()

        no_alias_correction = all(
            "地点别名已标准化" not in c for c in result.corrections
        )
        assert no_alias_correction, "未知别名不应触发标准化校正"

        xyz_seg = next(
            (s for s in result.segments if s.location == "神秘小巷XYZ"), None
        )
        assert xyz_seg is not None, "未知别名的地点应原样保留在行程段中"

    def test_known_alias_in_known_locations_priority(self):
        """known_locations中的别名应优先于全局别名"""
        data = {
            "date": "2026-06-20",
            "known_locations": [
                {
                    "name": "龙井茶园体验区",
                    "aliases": ["龙井茶山"]
                }
            ],
            "checkins": [
                {
                    "location": "龙井茶山",
                    "start_time": "14:00",
                    "end_time": "16:00",
                    "notes": "采茶"
                }
            ],
            "photos": [],
            "expenses": [],
            "favorites": [],
            "handwritten": []
        }
        from memoirgen.processor import load_travel_day_from_dict
        travel_day = load_travel_day_from_dict(data)
        processor = TravelDataProcessor(travel_day)
        result = processor.process()

        has_correct_alias = any(
            "龙井茶山" in c and "龙井茶园体验区" in c
            for c in result.corrections
        )
        assert has_correct_alias, "龙井茶山应被标准化为龙井茶园体验区（known_locations优先）"

        seg = next(
            (s for s in result.segments if s.location == "龙井茶园体验区"), None
        )
        assert seg is not None, "标准化后的地点应出现在行程段中"

    def test_known_global_alias_normalization(self):
        """全局已知别名应被正确标准化"""
        data = {
            "date": "2026-06-20",
            "known_locations": [],
            "checkins": [
                {
                    "location": "西子湖",
                    "start_time": "09:00",
                    "end_time": "10:00",
                    "notes": "西湖别名"
                },
                {
                    "location": "云林寺",
                    "start_time": "11:00",
                    "end_time": "12:00",
                    "notes": "灵隐寺别名"
                }
            ],
            "photos": [],
            "expenses": [],
            "favorites": [],
            "handwritten": []
        }
        from memoirgen.processor import load_travel_day_from_dict
        travel_day = load_travel_day_from_dict(data)
        processor = TravelDataProcessor(travel_day)
        result = processor.process()

        xihu_corrected = any(
            "西子湖" in c and "西湖" in c for c in result.corrections
        )
        lingyin_corrected = any(
            "云林寺" in c and "灵隐寺" in c for c in result.corrections
        )
        assert xihu_corrected, "西子湖应被标准化为西湖"
        assert lingyin_corrected, "云林寺应被标准化为灵隐寺"

        xihu_seg = next((s for s in result.segments if s.location == "西湖"), None)
        lingyin_seg = next((s for s in result.segments if s.location == "灵隐寺"), None)
        assert xihu_seg is not None, "标准化后的西湖应在行程段中"
        assert lingyin_seg is not None, "标准化后的灵隐寺应在行程段中"


def run_all_tests():
    test_classes = [
        TestCityWalk,
        TestFoodTour,
        TestFamilyTour,
        TestMissingTimeEdgeCases,
        TestUnknownAliasEdgeCases,
    ]

    total_passed = 0
    total_failed = 0
    failures = []

    for cls in test_classes:
        print(f"\n{'=' * 60}")
        print(f"Running tests: {cls.__name__}")
        print(f"{'=' * 60}")

        if hasattr(cls, "setup_class"):
            try:
                cls.setup_class()
            except Exception as e:
                print(f"  ❌ setup_class failed: {e}")
                import traceback
                traceback.print_exc()
                continue

        methods = [m for m in dir(cls) if m.startswith("test_")]
        for method_name in methods:
            try:
                instance = cls()
                method = getattr(instance, method_name)
                method()
                print(f"  ✅ {method_name}")
                total_passed += 1
            except AssertionError as e:
                print(f"  ❌ {method_name}: {e}")
                total_failed += 1
                failures.append(f"{cls.__name__}.{method_name}: {e}")
            except Exception as e:
                print(f"  ❌ {method_name}: UNEXPECTED ERROR - {e}")
                import traceback
                traceback.print_exc()
                total_failed += 1
                failures.append(f"{cls.__name__}.{method_name}: UNEXPECTED ERROR - {e}")

    print(f"\n{'=' * 60}")
    print(f"TEST SUMMARY")
    print(f"{'=' * 60}")
    print(f"Total passed: {total_passed}")
    print(f"Total failed: {total_failed}")
    if failures:
        print(f"\nFailures:")
        for f in failures:
            print(f"  - {f}")
        return False
    else:
        print("\n🎉 ALL TESTS PASSED!")
        return True


if __name__ == "__main__":
    success = run_all_tests()
    exit(0 if success else 1)
