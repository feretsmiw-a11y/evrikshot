"""Добавляет О и П в кириллическое подмножество Pixelify Sans.

В исходном файле шрифта (OFL, Pixelify Sans) кириллический сабсет не содержит
заглавных О и П — браузер подставляет их из латинского сабсета, где стоят
латинские O/P. Из-за этого «СОЛО» выглядело как «СOLO», а «ЛОЖНОСТЬ» — как
латинская смесь. Здесь формы О и П берутся из существующих глифов (рисунок
одинаковый — это пиксельный шрифт с одинаковыми латинскими и кириллическими
формами) и добавляются прямо в кириллический файл.
"""
import os
import sys
from fontTools.ttLib import TTFont

def patch(cyr_path, lat_path, weight):
    cyr = TTFont(cyr_path)
    lat = TTFont(lat_path)
    cyr_cmap = cyr.getBestCmap()
    lat_cmap = lat.getBestCmap()
    # куда вставлять: глифы идут по алфавиту, поэтому добавляем в конец
    # таблицы и просто расширяем cmap
    names = set(cyr.getGlyphOrder())
    added = []
    for cp, src in ((0x41E, 'O'), (0x41F, 'P')):
        if cp in cyr_cmap:
            continue
        src_name = lat_cmap[ord(src)]
        new_name = f'uni{cp:04X}'
        cyr.setGlyphOrder(cyr.getGlyphOrder() + [new_name])
        cyr['glyf'][new_name] = lat['glyf'][src_name]
        if 'hmtx' in cyr:
            cyr['hmtx'][new_name] = lat['hmtx'][src_name]
        if 'vmtx' in cyr and src_name in lat['vmtx'].metrics:
            cyr['vmtx'][new_name] = lat['vmtx'][src_name]
        for table in cyr['cmap'].tables:
            if table.isUnicode():
                table.cmap[cp] = new_name
        added.append((cp, src_name, new_name))
    # hhea.numOfHMetrics / maxp обновляет fontTools при сохранении
    cyr['maxp'].numGlyphs = len(cyr.getGlyphOrder())
    cyr.save(cyr_path)
    print(f'{weight}: добавлено {len(added)} -> {[a[2] for a in added]}')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = os.path.join(ROOT, 'fonts')

for w in (400, 500, 600, 700):
    patch(os.path.join(FONTS, f'pixelify-sans-cyrillic-{w}-normal.woff2'),
          os.path.join(FONTS, f'pixelify-sans-latin-{w}-normal.woff2'), w)
