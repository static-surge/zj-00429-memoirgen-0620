import json
import sys
import os
from pathlib import Path

try:
    import click
except ImportError:
    print("请先安装依赖: pip install click")
    sys.exit(1)

from .processor import TravelDataProcessor, load_travel_day_from_json, load_travel_day_from_dict, RecallPackageGenerator
from .generator import MemoirGenerator, format_markdown, format_json, format_recall_markdown, format_recall_json
from .models import ShareStyle


SAMPLES_DIR = Path(__file__).parent.parent / "samples"

SAMPLE_STYLE_MAP = {
    "city_walk": ShareStyle.CITY_WALK,
    "food_tour": ShareStyle.FOOD_TOUR,
    "family_tour": ShareStyle.FAMILY_TOUR,
}

STYLE_CHOICES = ["general", "family_tour", "food_tour", "city_walk"]
STYLE_LABELS = {
    "general": "通用分享",
    "family_tour": "亲子游分享",
    "food_tour": "美食探店分享",
    "city_walk": "城市漫步分享",
}


@click.group()
@click.version_option(version="1.0.0", prog_name="memoirgen")
def cli():
    """MemoirGen - 杭州数字导游游记整理工具

    将一天内的打卡点、照片备注、消费记录、收藏景点和手写片段
    整理成一份可分享的游记草稿。
    """
    pass


@cli.command()
@click.argument("input_file", type=click.Path(exists=True, dir_okay=False))
@click.option("-o", "--output", "output_file", type=click.Path(dir_okay=False),
              help="输出文件路径，默认输出到控制台")
@click.option("-f", "--format", "output_format", type=click.Choice(["markdown", "json", "both"]),
              default="markdown", help="输出格式（markdown/json/both），默认markdown")
@click.option("-s", "--style", "share_style",
              type=click.Choice(STYLE_CHOICES),
              default="general",
              help="分享风格：通用(general)/亲子游(family_tour)/美食探店(food_tour)/城市漫步(city_walk)，默认general")
def generate(input_file, output_file, output_format, share_style):
    """从输入的JSON数据生成游记草稿

    INPUT_FILE: 旅游数据JSON文件路径
    """
    try:
        travel_day = load_travel_day_from_json(input_file)
    except Exception as e:
        click.echo(f"❌ 读取输入文件失败: {e}", err=True)
        sys.exit(1)

    processor = TravelDataProcessor(travel_day)
    result = processor.process()

    style = ShareStyle(share_style)
    click.echo(f"🎨 使用分享风格: {STYLE_LABELS[share_style]}")

    generator = MemoirGenerator(result, travel_day.date, share_style=style)
    output = generator.generate()

    _write_output(output, output_file, output_format)


@cli.command()
@click.option("--type", "sample_type",
              type=click.Choice(["city_walk", "food_tour", "family_tour", "all"]),
              default="all", help="样例类型，默认all")
@click.option("-o", "--output-dir", "output_dir", type=click.Path(file_okay=False),
              help="输出目录，默认为当前目录下的 output/")
@click.option("-f", "--format", "output_format", type=click.Choice(["markdown", "json", "both"]),
              default="markdown", help="输出格式，默认markdown")
@click.option("-s", "--style", "share_style",
              type=click.Choice(STYLE_CHOICES + ["auto"]),
              default="auto",
              help="分享风格，默认auto（根据样例类型自动匹配）")
def sample(sample_type, output_dir, output_format, share_style):
    """使用内置样例数据生成游记草稿

    包含三种样例：城市漫步(city_walk)、美食探店(food_tour)、亲子游(family_tour)
    """
    if output_dir:
        out_dir = Path(output_dir)
    else:
        out_dir = Path.cwd() / "output"

    out_dir.mkdir(parents=True, exist_ok=True)

    sample_map = {
        "city_walk": "city_walk.json",
        "food_tour": "food_tour.json",
        "family_tour": "family_tour.json",
    }

    samples_to_run = ["city_walk", "food_tour", "family_tour"] if sample_type == "all" else [sample_type]

    for name in samples_to_run:
        sample_file = SAMPLES_DIR / sample_map[name]
        if not sample_file.exists():
            click.echo(f"⚠️  样例文件不存在: {sample_file}")
            continue

        click.echo(f"📝 正在生成样例: {name}")
        try:
            travel_day = load_travel_day_from_json(str(sample_file))
        except Exception as e:
            click.echo(f"❌ 读取样例文件失败: {e}", err=True)
            continue

        processor = TravelDataProcessor(travel_day)
        result = processor.process()

        if share_style == "auto":
            style = SAMPLE_STYLE_MAP.get(name, ShareStyle.GENERAL)
        else:
            style = ShareStyle(share_style)
        click.echo(f"   🎨 分享风格: {STYLE_LABELS[style.value]}")

        generator = MemoirGenerator(result, travel_day.date, share_style=style)
        output = generator.generate()

        output_file = str(out_dir / f"{name}_memoir")
        _write_output(output, output_file, output_format)
        click.echo(f"✅ 已生成: {output_file}")


@cli.command()
def list_samples():
    """列出所有可用的样例类型"""
    samples = [
        ("city_walk", "城市漫步", "西湖沿线经典路线，包含断桥、苏堤、雷峰塔等", "city_walk"),
        ("food_tour", "美食探店", "河坊街、南宋御街美食之旅", "food_tour"),
        ("family_tour", "亲子游", "宋城、龙井村亲子一日游", "family_tour"),
    ]
    click.echo("可用样例类型:\n")
    for key, name, desc, style_key in samples:
        click.echo(f"  {key:<15} {name:<8} {desc}")
        click.echo(f"                  → 默认风格: {STYLE_LABELS.get(style_key, '通用')}")
    click.echo("")
    click.echo("可用分享风格:")
    for key, label in STYLE_LABELS.items():
        click.echo(f"  {key:<15} {label}")


@cli.command()
@click.argument("sample_type", type=click.Choice(["city_walk", "food_tour", "family_tour"]))
@click.option("-o", "--output", "output_file", type=click.Path(dir_okay=False),
              help="输出文件路径，默认输出到控制台")
def export_sample(sample_type, output_file):
    """导出样例数据JSON模板

    SAMPLE_TYPE: 样例类型（city_walk/food_tour/family_tour）
    """
    sample_map = {
        "city_walk": "city_walk.json",
        "food_tour": "food_tour.json",
        "family_tour": "family_tour.json",
    }
    sample_file = SAMPLES_DIR / sample_map[sample_type]

    with open(sample_file, "r", encoding="utf-8") as f:
        content = f.read()

    if output_file:
        with open(output_file, "w", encoding="utf-8") as f:
            f.write(content)
        click.echo(f"✅ 样例数据已导出到: {output_file}")
    else:
        click.echo(content)


@cli.command()
def list_styles():
    """列出所有可用的分享风格"""
    click.echo("可用分享风格:\n")
    for key, label in STYLE_LABELS.items():
        click.echo(f"  {key:<15} {label}")
    click.echo("")
    click.echo("使用方式:")
    click.echo("  memoirgen generate input.json -s family_tour")
    click.echo("  memoirgen sample --type food_tour -s food_tour")


@cli.command()
@click.argument("input_file", type=click.Path(exists=True, dir_okay=False))
@click.option("-o", "--output", "output_file", type=click.Path(dir_okay=False),
              help="输出文件路径，默认输出到控制台")
@click.option("-f", "--format", "output_format", type=click.Choice(["markdown", "json", "both"]),
              default="markdown", help="输出格式（markdown/json/both），默认markdown")
def recall(input_file, output_file, output_format):
    """生成回访素材包，整理可二次分享的内容

    从已生成游记、收藏景点、未使用照片和隐去素材中整理可回访片段，
    输出：回忆清单、可公开建议、需要确认的内容、素材补拍建议。

    INPUT_FILE: 旅游数据JSON文件路径
    """
    try:
        travel_day = load_travel_day_from_json(input_file)
    except Exception as e:
        click.echo(f"❌ 读取输入文件失败: {e}", err=True)
        sys.exit(1)

    click.echo(f"🔍 正在分析 {travel_day.date} 旅行数据...")

    processor = TravelDataProcessor(travel_day)
    result = processor.process()

    click.echo(f"   ✅ 已处理 {result.total_materials} 条素材")
    click.echo(f"   🔒 已识别 {len(result.sensitive_materials)} 条隐去素材")

    recall_gen = RecallPackageGenerator(travel_day, result)
    pkg = recall_gen.generate()

    click.echo(f"📝 提取 {len(pkg.memory_items)} 条回忆片段")
    click.echo(f"📸 发现 {len(pkg.unused_photos)} 张未使用照片")
    click.echo(f"⭐ 整理 {len(pkg.favorite_locations)} 个收藏景点")
    click.echo(f"📢 生成 {len(pkg.public_suggestions)} 条公开分享建议")
    click.echo(f"✅ 标记 {len(pkg.confirmation_items)} 项需确认内容")
    click.echo(f"📷 提出 {len(pkg.reshoot_suggestions)} 条补拍建议")

    _write_recall_output(pkg, output_file, output_format)


@cli.command()
@click.option("--type", "sample_type",
              type=click.Choice(["city_walk", "food_tour", "family_tour", "all"]),
              default="all", help="样例类型，默认all")
@click.option("-o", "--output-dir", "output_dir", type=click.Path(file_okay=False),
              help="输出目录，默认为当前目录下的 output/")
@click.option("-f", "--format", "output_format", type=click.Choice(["markdown", "json", "both"]),
              default="markdown", help="输出格式，默认markdown")
def recall_sample(sample_type, output_dir, output_format):
    """使用内置样例数据生成回访素材包

    包含三种样例：城市漫步(city_walk)、美食探店(food_tour)、亲子游(family_tour)
    """
    if output_dir:
        out_dir = Path(output_dir)
    else:
        out_dir = Path.cwd() / "output"

    out_dir.mkdir(parents=True, exist_ok=True)

    sample_map = {
        "city_walk": "city_walk.json",
        "food_tour": "food_tour.json",
        "family_tour": "family_tour.json",
    }

    samples_to_run = ["city_walk", "food_tour", "family_tour"] if sample_type == "all" else [sample_type]

    for name in samples_to_run:
        sample_file = SAMPLES_DIR / sample_map[name]
        if not sample_file.exists():
            click.echo(f"⚠️  样例文件不存在: {sample_file}")
            continue

        click.echo(f"📦 正在生成回访素材包: {name}")
        try:
            travel_day = load_travel_day_from_json(str(sample_file))
        except Exception as e:
            click.echo(f"❌ 读取样例文件失败: {e}", err=True)
            continue

        processor = TravelDataProcessor(travel_day)
        result = processor.process()

        recall_gen = RecallPackageGenerator(travel_day, result)
        pkg = recall_gen.generate()

        output_file = str(out_dir / f"{name}_recall")
        _write_recall_output(pkg, output_file, output_format)
        click.echo(f"✅ 已生成: {output_file}")


def _write_recall_output(pkg, output_file, output_format):
    if output_format == "markdown" or output_format == "both":
        md_content = format_recall_markdown(pkg)
        if output_file:
            md_path = output_file if output_file.endswith(".md") else output_file + ".md"
            with open(md_path, "w", encoding="utf-8") as f:
                f.write(md_content)
            click.echo(f"✅ Markdown回访素材包已保存: {md_path}")
        else:
            click.echo(md_content)

    if output_format == "json" or output_format == "both":
        json_content = format_recall_json(pkg)
        if output_file:
            json_path = output_file if output_file.endswith(".json") else output_file + ".json"
            with open(json_path, "w", encoding="utf-8") as f:
                f.write(json_content)
            click.echo(f"✅ JSON回访素材包已保存: {json_path}")
        else:
            click.echo("\n--- JSON 数据 ---\n")
            click.echo(json_content)


def _write_output(output, output_file, output_format):
    if output_format == "markdown" or output_format == "both":
        md_content = format_markdown(output)
        if output_file:
            md_path = output_file if output_file.endswith(".md") else output_file + ".md"
            with open(md_path, "w", encoding="utf-8") as f:
                f.write(md_content)
            click.echo(f"✅ Markdown游记已保存: {md_path}")
        else:
            click.echo(md_content)

    if output_format == "json" or output_format == "both":
        json_content = format_json(output)
        if output_file:
            json_path = output_file if output_file.endswith(".json") else output_file + ".json"
            with open(json_path, "w", encoding="utf-8") as f:
                f.write(json_content)
            click.echo(f"✅ JSON数据已保存: {json_path}")
        else:
            click.echo("\n--- JSON 数据 ---\n")
            click.echo(json_content)


def main():
    cli()


if __name__ == "__main__":
    main()
