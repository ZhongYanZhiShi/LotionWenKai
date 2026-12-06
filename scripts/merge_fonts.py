#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["fonttools==4.39.3"]
# ///

import argparse
from contextlib import contextmanager
from copy import deepcopy
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
from tempfile import NamedTemporaryFile, TemporaryDirectory
import unicodedata
from urllib.request import Request, urlopen
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from fontTools.misc.arrayTools import calcIntBounds
from fontTools.misc.roundTools import otRound
from fontTools.ttLib import TTFont, TTLibError
from fontTools.ttLib.tables import otTables
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
from fontTools.ttLib.tables._g_l_y_f import Glyph, GlyphCoordinates
from fontTools.ttLib.tables.ttProgram import Program


ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "cache"
MANIFEST = CACHE / "current.json"
LICENSES = ROOT / "licenses"
FONT_VERSION = "1.001"
OFL_URL = "https://openfontlicense.org/"
NOTICE_FILES = ("OFL.txt", "THIRD-PARTY-NOTICES.txt")
UPSTREAM_LICENSE_FILES = (
    "Apache-2.0.txt", "CC-BY-4.0.txt", "Devicon.txt", "Font-Awesome-6.5.1.txt", "Font-Awesome-7.3.1.txt",
    "Font-Awesome-Extension.txt", "Font-Awesome-Nerd-Fonts.txt", "Font-Logos.txt", "Hack.txt", "IEC-Power-Symbols.txt",
    "Material-Design-Icons.txt", "Nerd-Fonts-MIT.txt", "Octicons.txt", "Powerline-Extra.txt", "Powerline-Symbols.txt",
    "Seti-UI.txt",
)
LOTION_VERSION = "1.012"
LOTION_REVISION = "eca92f34baf5ad7535602ac640bb9d45d0a2db07"
LOTION_TTF = "Lotion-Regular.ttf"
LOTION_FILES = {
    LOTION_TTF: "293585006948c0809eadf70c6e1a5fc0c559354a95d33c51a0c1ae6b64050af0",
    "LICENSE": "df94baa9722a484414f2fe5d46adc8febf949fed5218e0e13441a55dd101b01b",
}
LONG_ARROW_LIGATURE = "equal_equal_greater.liga"
NERD_ARCHIVE = "NerdFontsSymbolsOnly.zip"
NERD_TTF = "SymbolsNerdFontMono-Regular.ttf"
WEIGHTS = ("light", "regular", "medium")
VARIANTS = ("mono", "original")
BOX_DRAWING_AND_BLOCKS = range(0x2500, 0x25A0)
INSTALLED_FONTS = Path.home() / "Library" / "Fonts"


def wenkai_filename(variant, weight):
    family = "LXGWWenKaiMono" if variant == "mono" else "LXGWWenKai"
    return f"{family}-{weight.title()}.ttf"


def open_url(url):
    headers = {"User-Agent": "LotionWenKaiMerge"}
    if url.startswith("https://api.github.com/"):
        headers["Accept"] = "application/vnd.github+json"
    request = Request(url, headers=headers)
    return urlopen(request, timeout=45)


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def has_digest(path, expected):
    return path.is_file() and sha256(path) == expected


@contextmanager
def atomic_output(destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, prefix=f".{destination.name}.", delete=False) as file:
        staging = Path(file.name)
    try:
        yield staging
        staging.chmod(0o644)
        staging.replace(destination)
    finally:
        staging.unlink(missing_ok=True)


def cache_file(group, version, name, url, digest, local=None):
    relative = Path(group) / version / digest[:12] / name
    destination = CACHE / relative
    if has_digest(destination, digest):
        print(f"{name}  命中缓存")
    else:
        with atomic_output(destination) as staging:
            if local is not None and has_digest(local, digest):
                print(f"{name}  复制已校验的本机文件")
                shutil.copyfile(local, staging)
            else:
                print(f"{name}  下载官方文件", flush=True)
                with open_url(url) as response, staging.open("wb") as file:
                    shutil.copyfileobj(response, file)
            if not has_digest(staging, digest):
                raise ValueError(f"{name} 的 SHA-256 与源文件记录不一致")
    return {"file": relative.as_posix(), "sha256": digest}


def latest_release(repository, group, names, reuse_installed=False):
    with open_url(f"https://api.github.com/repos/{repository}/releases/latest") as response:
        release = json.load(response)
    version = release["tag_name"]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]*", version):
        raise ValueError(f"{repository} 的版本标签格式异常")
    assets = {asset["name"]: asset for asset in release["assets"]}
    files = {}
    for name in names:
        asset = assets.get(name)
        digest = asset.get("digest") if asset else None
        if not digest or not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
            raise ValueError(f"{repository} {version} 缺少 {name} 或其 SHA-256")
        local = INSTALLED_FONTS / name if reuse_installed else None
        files[name] = cache_file(group, version, name, asset["browser_download_url"], digest[7:], local)
    return {"version": version, "files": files}


def update():
    lotion_files = {}
    for name, digest in LOTION_FILES.items():
        path = f"ttf/{name}" if name == LOTION_TTF else name
        url = f"https://gitlab.com/nefertiti/lotion-dist/-/raw/{LOTION_REVISION}/{path}"
        lotion_files[name] = cache_file("lotion", LOTION_VERSION, name, url, digest)
    sources = {
        "lotion": {"version": LOTION_VERSION, "revision": LOTION_REVISION, "files": lotion_files},
        "nerd-fonts": latest_release("ryanoasis/nerd-fonts", "nerd-fonts", (NERD_ARCHIVE,)),
        "wenkai": latest_release(
            "lxgw/LxgwWenKai", "wenkai",
            (wenkai_filename(variant, weight) for variant in VARIANTS for weight in WEIGHTS),
            reuse_installed=True,
        ),
    }
    with ZipFile(cached_path(sources["nerd-fonts"], NERD_ARCHIVE)) as archive:
        archive.getinfo(NERD_TTF)
    encoded = json.dumps(sources, indent=2) + "\n"
    if not MANIFEST.is_file() or MANIFEST.read_text(encoding="utf-8") != encoded:
        with atomic_output(MANIFEST) as staging:
            staging.write_text(encoded, encoding="utf-8")
    for group, source in sources.items():
        print(f"{group}  {source['version']}")


def cached_path(source, name):
    asset = source["files"][name]
    path = CACHE / asset["file"]
    if not has_digest(path, asset["sha256"]):
        raise ValueError(f"{name} 的缓存缺失或校验失败，请先运行 update")
    return path


def is_wide_chinese(cp, advance, em):
    if advance != em and (advance <= 0 or unicodedata.east_asian_width(chr(cp)) not in ("W", "F")):
        return False
    return (
        0x2E80 <= cp <= 0x2FDF
        or 0x2FF0 <= cp <= 0x303F
        or 0x3100 <= cp <= 0x312F
        or 0x31A0 <= cp <= 0x31EF
        or 0x3400 <= cp <= 0x4DBF
        or 0x4E00 <= cp <= 0x9FFF
        or 0xF900 <= cp <= 0xFAFF
        or 0x20000 <= cp <= 0x2FA1F
        or 0x30000 <= cp <= 0x3347F
        or 0xFE30 <= cp <= 0xFE4F
        or cp == 0x30FB
        or (0xFF01 <= cp <= 0xFF60 and unicodedata.category(chr(cp))[0] in "PS")
        or 0xFFE0 <= cp <= 0xFFE6
    )


def add_glyphs(base, donor, mapping, kind, cmap, cell, mono):
    target_glyf = base["glyf"]
    source_glyf = donor["glyf"]
    source_metrics = donor["hmtx"]
    target_os2 = base["OS/2"]
    scale_em = base["head"].unitsPerEm / donor["head"].unitsPerEm
    target_line = base["hhea"]
    row_height = target_line.ascent - target_line.descent + target_line.lineGap
    row_center = (target_line.ascent + target_line.descent) / 2
    donor_line = donor["hhea"]
    donor_center = (donor_line.ascent + donor_line.descent) / 2
    if kind == "box":
        block = source_glyf[donor.getBestCmap()[0x2588]]
        box_scale_y = row_height / (block.yMax - block.yMin)
        box_shift_y = row_center - (block.yMax + block.yMin) / 2 * box_scale_y
    names = []
    for cp, source_name in sorted(mapping.items()):
        shape = source_glyf[source_name]
        old_width, old_bearing = source_metrics[source_name]
        if kind == "nerd":
            width = cell
            scale_x = scale_y = cell / old_width
            bearing = otRound(old_bearing * scale_x)
            if 0xE0B0 <= cp <= 0xE0B3:
                scale_x = cell / (shape.xMax - shape.xMin)
                scale_y = row_height / (donor_line.ascent - donor_line.descent + donor_line.lineGap)
                bearing = 0
            shift_y = row_center - donor_center * scale_y
        elif kind == "box":
            width = cell
            scale_x, scale_y = cell / old_width, box_scale_y
            bearing = otRound(old_bearing * scale_x)
            shift_y = box_shift_y
        else:
            design_width = otRound(old_width * scale_em)
            width = 2 * cell if mono else design_width
            scale_x = scale_y = scale_em
            bearing = otRound(old_bearing * scale_x + (width - design_width) / 2)
            shift_y = 0

        points, contours, flags = shape.getCoordinates(source_glyf)
        glyph = Glyph()
        glyph.numberOfContours = len(contours)
        if contours:
            coordinates = GlyphCoordinates(points)
            coordinates.scale((scale_x, scale_y))
            coordinates.translate((bearing - otRound(min(x for x, _ in coordinates)), shift_y))
            _, y_min, _, y_max = calcIntBounds(coordinates)
            target_os2.usWinAscent = max(target_os2.usWinAscent, y_max)
            target_os2.usWinDescent = max(target_os2.usWinDescent, -y_min)
            glyph.coordinates = coordinates
            glyph.endPtsOfContours = list(contours)
            glyph.flags = bytearray(flags)
            glyph.program = Program()
            glyph.program.fromBytecode([])
        else:
            bearing = 0
        glyph_name = f"{kind}.uni{cp:04X}"
        target_glyf.glyphs[glyph_name] = glyph
        base["hmtx"][glyph_name] = (width, bearing)
        cmap[cp] = glyph_name
        names.append(glyph_name)
    return names


def add_long_arrow_ligature(font, cell):
    outlines = font["glyf"]
    metrics = font["hmtx"]
    source_name = "equal_greater.liga"
    source_width, bearing = metrics[source_name]
    width = 3 * cell
    extension = width - source_width
    glyph = deepcopy(outlines[source_name])
    # Only the two shaft ends share the leftmost x coordinate.
    for index, (x, y) in enumerate(glyph.coordinates):
        if x != glyph.xMin:
            glyph.coordinates[index] = (x + extension, y)
    glyph.program.fromBytecode([])
    outlines.glyphs[LONG_ARROW_LIGATURE] = glyph
    metrics[LONG_ARROW_LIGATURE] = (width, bearing)

    # shortcut: lookup indices are specific to Lotion 1.012, recheck when updating Lotion.
    lookups = font["GSUB"].table.LookupList.Lookup
    liga_index = 1
    liga = lookups[liga_index].SubTable[0]
    ligature = otTables.Ligature()
    ligature.Component = ["equal", "greater"]
    ligature.LigGlyph = LONG_ARROW_LIGATURE
    liga.ligatures["equal"].insert(0, ligature)

    calt = lookups[5].SubTable[0]
    equal_rules = calt.ChainSubRuleSet[calt.Coverage.glyphs.index("equal")]
    substitution = otTables.SubstLookupRecord()
    substitution.SequenceIndex = 0
    substitution.LookupListIndex = liga_index
    rule = otTables.ChainSubRule()
    rule.Backtrack = []
    rule.Input = ["equal", "greater"]
    rule.LookAhead = []
    rule.SubstLookupRecord = [substitution]
    equal_rules.ChainSubRule.insert(0, rule)
    return LONG_ARROW_LIGATURE


def add_unicode_cmap(font, cmap):
    bmp = {cp: name for cp, name in cmap.items() if cp < 0xFFFF}
    for table in font["cmap"].tables:
        if table.isUnicode() and table.format == 4:
            table.cmap = bmp
    for platform, encoding in ((0, 4), (3, 10)):
        table = CmapSubtable.newSubtable(12)
        table.platformID, table.platEncID, table.language = platform, encoding, 0
        table.cmap = cmap
        font["cmap"].tables.append(table)


def name_font(font, family, style, versions, license_metadata):
    postscript = f"{family.replace(' ', '')}-{style}"
    names = font["name"]
    legacy_family = family if style == "Regular" else f"{family} {style}"
    values = {
        1: legacy_family,
        2: "Regular",
        3: f"{postscript};{versions}",
        4: f"{family} {style}",
        5: f"Version {FONT_VERSION}; {versions}",
        6: postscript,
        10: f"Based on {versions}.",
        16: family,
        17: style,
        **license_metadata,
    }
    for name_id, value in values.items():
        names.setName(value, name_id, 3, 1, 0x409)
    font["head"].fontRevision = float(FONT_VERSION)
    return postscript


def verify_font(path, original_path, cmap, expected_metrics, expected_gsub, family, weight_class, license_metadata):
    with TTFont(path, checkChecksums=2) as exported, TTFont(original_path) as original:
        assert exported.getBestCmap() == cmap, "合成后的码位映射与预期不符"
        assert exported["name"].getBestFamilyName() == family, "字体家族名称不符"
        for name_id, value in license_metadata.items():
            assert exported["name"].getDebugName(name_id) == value, f"字体许可字段 {name_id} 不符"
        assert exported["OS/2"].usWeightClass == weight_class, "字体字重不符"
        assert exported["hmtx"].metrics == expected_metrics, "字体字宽与预期不符"
        original_arrow_width = sum(exported["hmtx"][cmap[ord(char)]][0] for char in "==>")
        assert exported["hmtx"][LONG_ARROW_LIGATURE][0] == original_arrow_width, "==> 连字字宽与原字符序列不符"
        assert exported.getTableData("GSUB") == expected_gsub, "字体替换规则与预期不符"
        for tag in ("GPOS", "GDEF", "fpgm", "prep", "cvt "):
            assert exported.getTableData(tag) == original.getTableData(tag), tag
        source_outlines = original["glyf"]
        merged_outlines = exported["glyf"]
        for name in original.getBestCmap().values():
            assert merged_outlines[name].compile(merged_outlines) == source_outlines[name].compile(source_outlines), name


def merge(lotion_path, nerd, wenkai_path, variant, weight, versions, copyright_text, release_notices, output_dir):
    mono = variant == "mono"
    with TTFont(lotion_path, recalcTimestamp=False) as base, TTFont(wenkai_path) as wenkai:
        cmap = dict(base.getBestCmap())
        original_order = list(base.getGlyphOrder())
        cell = base["hmtx"][cmap[ord("A")]][0]
        nerd_map = {
            cp: name for cp, name in nerd.getBestCmap().items()
            if cp not in cmap and nerd["hmtx"][name][0] > 0
        }
        donor_map = wenkai.getBestCmap()
        donor_metrics = wenkai["hmtx"]
        donor_em = wenkai["head"].unitsPerEm
        # Symbols Only omits the box and block characters included by the old patched Lotion.
        box_map = {
            cp: donor_map[cp] for cp in BOX_DRAWING_AND_BLOCKS
            if cp in donor_map and cp not in cmap and cp not in nerd_map
        }
        chinese_map = {
            cp: name for cp, name in donor_map.items()
            if cp not in cmap and cp not in nerd_map and cp not in box_map
            and is_wide_chinese(cp, donor_metrics[name][0], donor_em)
        }
        if not {0xE0B0, 0xF115}.issubset(nerd_map) or not set(map(ord, "中，。")).issubset(chinese_map):
            raise ValueError("源字体缺少代表性的 Nerd 图标或中文字符")
        if not set(BOX_DRAWING_AND_BLOCKS) <= cmap.keys() | nerd_map.keys() | box_map.keys():
            raise ValueError("源字体缺少部分终端框线或方块字符")
        for donor, mapping, kind in ((nerd, nerd_map, "nerd"), (wenkai, box_map, "box"), (wenkai, chinese_map, "wenkai")):
            if mapping:
                original_order.extend(add_glyphs(base, donor, mapping, kind, cmap, cell, mono))
        original_order.append(add_long_arrow_ligature(base, cell))
        if len(original_order) > 65535:
            raise ValueError("合成后的字形数量超出 TrueType 上限")
        base.setGlyphOrder(original_order)
        add_unicode_cmap(base, cmap)
        family = "Lotion WenKai Mono" if mono else "Lotion WenKai"
        license_metadata = release_notices or {
            0: "\n".join(filter(None, (
                copyright_text, wenkai["name"].getDebugName(0), nerd["name"].getDebugName(0),
            ))),
            13: "Based on SIL Open Font License 1.1 font software. This build's third-party notices need review.",
            14: OFL_URL,
        }
        postscript = name_font(base, family, weight.title(), versions, license_metadata)
        base["post"].isFixedPitch = int(mono)
        metrics = base["OS/2"]
        metrics.panose.bProportion = 9 if mono else 0
        metrics.usWeightClass = wenkai["OS/2"].usWeightClass
        metrics.recalcUnicodeRanges(base)
        metrics.recalcAvgCharWidth(base)
        if "DSIG" in base:
            del base["DSIG"]
        destination = output_dir / f"{postscript}.ttf"
        with atomic_output(destination) as staging:
            expected_gsub = base.getTableData("GSUB")
            base.save(staging, reorderTables=True)
            verify_font(
                staging, lotion_path, cmap, base["hmtx"].metrics, expected_gsub, family, metrics.usWeightClass,
                license_metadata,
            )
    print(
        f"{destination}  {len(nerd_map):,} 图标及符号，"
        f"{len(box_map):,} 框线及方块，{len(chinese_map):,} 文楷字符",
        flush=True,
    )
    return destination


def audited_license_metadata(sources, license_dir):
    if sources != json.loads((license_dir / "sources.json").read_text(encoding="utf-8")):
        return None
    ofl, notices = [(license_dir / name).read_text(encoding="utf-8").strip() for name in NOTICE_FILES]
    ofl_header = ofl.split("\n\nThis Font Software is licensed", 1)[0]
    credits = [line for line in notices.splitlines() if line.startswith(("Copyright ", "Attribution: "))]
    mit_scope = "The MIT terms in the Hack notice below also apply to the MIT-licensed components listed above."
    upstream_licenses = [
        (license_dir / "upstream" / name).read_text(encoding="utf-8").strip()
        for name in ("Hack.txt", "Material-Design-Icons.txt", "Apache-2.0.txt", "Font-Logos.txt")
    ]
    return {
        0: "\n".join(dict.fromkeys((*ofl_header.splitlines(), *credits))),
        13: "\n\n".join((ofl, notices, mit_scope, *upstream_licenses)),
        14: OFL_URL,
    }


def build(variant, weight, output_dir, *, for_release=False, license_dir=LICENSES):
    if not MANIFEST.is_file():
        raise ValueError("找不到字体缓存，请先运行 update")
    sources = json.loads(MANIFEST.read_text(encoding="utf-8"))
    release_notices = audited_license_metadata(sources, license_dir)
    if release_notices is None:
        if for_release:
            raise ValueError("缓存版本或 SHA-256 与 licenses/sources.json 不符，请先核对上游许可和声明")
        print("当前源文件尚无对应的发布许可声明，本次构建供本地使用。", flush=True)
    lotion = sources["lotion"]
    nerd = sources["nerd-fonts"]
    wenkai = sources["wenkai"]
    lotion_path = cached_path(lotion, LOTION_TTF)
    copyright_text = cached_path(lotion, "LICENSE").read_text(encoding="utf-8").splitlines()[0]
    with ZipFile(cached_path(nerd, NERD_ARCHIVE)) as archive:
        icons = BytesIO(archive.read(NERD_TTF))
    versions = f"Lotion {lotion['version']}, Nerd Fonts {nerd['version']}, LXGW WenKai {wenkai['version']}"
    variants = VARIANTS if variant == "all" else (variant,)
    weights = WEIGHTS if weight == "all" else (weight,)
    fonts = []
    with TTFont(icons) as symbols:
        for selected_variant in variants:
            for selected_weight in weights:
                source_name = wenkai_filename(selected_variant, selected_weight)
                path = merge(
                    lotion_path, symbols, cached_path(wenkai, source_name), selected_variant,
                    selected_weight, versions, copyright_text, release_notices, output_dir,
                )
                fonts.append(path)
    return fonts


def package(output_dir):
    destination = output_dir / f"LotionWenKai-{FONT_VERSION}.zip"
    output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".package-", dir=output_dir) as workspace:
        staging = Path(workspace)
        license_dir = staging / "licenses"
        shutil.copytree(LICENSES, license_dir)
        fonts = build("all", "all", staging, for_release=True, license_dir=license_dir)
        packaged = staging / destination.name
        with ZipFile(packaged, "w", compression=ZIP_DEFLATED) as archive:
            for path in fonts:
                archive.write(path, path.name)
            for name in NOTICE_FILES:
                archive.write(license_dir / name, name)
            for name in UPSTREAM_LICENSE_FILES:
                archive.write(license_dir / "upstream" / name, f"licenses/{name}")
        for path in fonts:
            path.replace(output_dir / path.name)
        packaged.replace(destination)
    print(f"{destination}  6 个字体及许可证", flush=True)


def main():
    parser = argparse.ArgumentParser(description="更新字体缓存并合成 Lotion WenKai TTF")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("update", help="核对官方正式版，下载或复用校验一致的源文件")
    make = commands.add_parser("build", help="使用本地缓存离线合成")
    make.add_argument(
        "--variant", type=str.lower, choices=(*VARIANTS, "all"), default="mono",
        help="mono 保持终端列宽，original 保留文楷原始字宽，默认 mono",
    )
    make.add_argument("--weight", type=str.lower, choices=(*WEIGHTS, "all"), default="regular", help="默认 regular")
    make.add_argument("--output-dir", type=Path, default=ROOT / "dist", help="默认项目根目录下的 dist")
    pack = commands.add_parser("package", help="离线合成并打包全部 6 个字体和许可证")
    pack.add_argument("--output-dir", type=Path, default=ROOT / "dist", help="默认项目根目录下的 dist")
    args = parser.parse_args()
    try:
        if args.command == "update":
            update()
        elif args.command == "package":
            package(args.output_dir)
        else:
            build(args.variant, args.weight, args.output_dir)
    except (AssertionError, OSError, KeyError, ValueError, BadZipFile, TTLibError) as error:
        parser.exit(1, f"{args.command} 失败\n{error}\n")


if __name__ == "__main__":
    main()
