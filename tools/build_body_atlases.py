"""Bake System Explorer body icon spectra from the existing celestial artwork.

Build-only dependencies: Pillow and NumPy. Run from any directory.
Each atlas cell is a fixed terrain or body design, varied by temperature down
the rows and atmospheric pressure across the columns. The app only crops images.
"""

import hashlib
import json
import re
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "ui" / "assets"
SOURCE = ASSETS / "celestial"
DEST = ASSETS / "bodies" / "spectra"
INDEX = ROOT / "ui" / "src" / "body-atlas.js"
TILE = 96
BINS = 4
GROUPS_PER_ROW = 3
GROUP_SIZE = TILE * BINS
SHEET_SIZE = GROUP_SIZE * GROUPS_PER_ROW


@dataclass(frozen=True)
class Surface:
    master: str
    dry: str
    bright: str
    water: float = 0
    frost: float = 0.45
    haze: str = "80b7e6"
    shape: str = "sphere"


# Coastline coverage and optical tint describe the illustration, not game data.
ROCK = Surface("0-1", "66646a", "c9c7ca")
MOUNTAIN = Surface("10-2", "6a645d", "dacaaf")
RIFT = Surface("10-1", "795445", "d1ae94")
GRASS = Surface("10-3", "756949", "c3ad70", .27)
FOREST = Surface("2-0", "4e6554", "9aaf6f", .38)
JUNGLE = Surface("2-2", "326752", "7fac65", .44)
BOREAL = Surface("10-0", "50635b", "9bac83", .30, .68)
TUNDRA = Surface("10-0", "727c7d", "bbc8bf", .23, .76)
SWAMP = Surface("2-2", "526a4d", "9caf74", .64, .30)
ARID = Surface("2-3", "a56943", "e4bb72", .19, .43)
SAND = Surface("2-3", "a47c57", "e9c891", .11, .40)
ICE = Surface("9-1", "6e8f9e", "d6eaed", 0, .96)
OCEAN = Surface("2-2", "387b78", "77b99e", .98, .45)
HYDROCARBON = Surface("11-2", "8c623b", "d7a671", 0, .34, "e6b87d")
ETHANE = Surface("10-3", "756444", "cda872", .36, .32, "e1b477")
AMMONIA = Surface("11-3", "778691", "dce2d0", .14, .72, "b4dbcb")
SULPHUR = Surface("9-0", "a37935", "f2d582", 0, .35, "e8ce88")
VOLCANIC = Surface("2-1", "6a453d", "d89b70", 0, .22, "e6ad8a")


TERRAINS = {
    "Barren": ROCK,
    "Steppe": GRASS,
    "Mountain": MOUNTAIN,
    "Temperate Forest": FOREST,
    "Jungle": JUNGLE,
    "Tundra": TUNDRA,
    "Swamp": SWAMP,
    "Forested Mountain": replace(FOREST, master="10-2"),
    "Jungle Mountain": replace(JUNGLE, master="10-2"),
    "Desert": SAND,
    "Taiga": BOREAL,
    "Archipelago": replace(OCEAN, water=.91),
    "Rift Valleys": RIFT,
    "Forested Rift Valley": replace(FOREST, master="10-1"),
    "Jungle Rift Valley": replace(JUNGLE, master="10-1"),
    "Savanna": replace(GRASS, dry="8d7950", bright="d9c486", water=.26),
    "Chapparal": replace(GRASS, dry="7a6c4a", bright="b5ad79", water=.23),
    "Prairie": replace(GRASS, bright="c8ba76"),
    "Sub-Tropical": replace(JUNGLE, dry="566f4f", bright="a9bc78"),
    "Sub-Tropical Mountain": replace(JUNGLE, master="10-2", dry="566f4f", bright="a9bc78"),
    "Sub-Tropical Rift Valley": replace(JUNGLE, master="10-1", dry="566f4f", bright="a9bc78"),
    "Cold Desert": replace(SAND, dry="87796b", bright="d1c6ad", frost=.69),
    "Ice Fields": ICE,
    "Desert Mountain": replace(SAND, master="10-2"),
    "Alpine Grasslands": replace(GRASS, master="10-2", bright="c4c68b", frost=.62),
    "Alpine Forests": replace(BOREAL, master="10-2"),
    "Rainforest": replace(JUNGLE, dry="3a6e56", bright="97b477", water=.51),
    "Mountain Rainforest": replace(JUNGLE, master="10-2", dry="3a6e56", bright="97b477", water=.51),
    "Cold Steppe": replace(GRASS, dry="74796b", bright="b6be89", frost=.68),
    "Coniferous Forest": replace(BOREAL, dry="44645b", bright="97b483", frost=.62),
    "Arid": ARID,
    "Arid Mountain": replace(ARID, master="10-2"),
    "Arid Rift Valleys": replace(ARID, master="10-1"),
    "Grassland": replace(GRASS, dry="667b50", bright="b3c77a"),
    "Boreal Forest": BOREAL,
    "Boreal Mountain Forest": replace(BOREAL, master="10-2"),
    "Subarctic": replace(TUNDRA, master="9-3", frost=.83, water=.17),
    "Subarctic Mountain": replace(TUNDRA, master="10-2", frost=.83, water=.17),
    "Hot Desert": replace(SAND, dry="a16a3d", bright="f0c080", water=.07, frost=.25),
    "Cold Desert Mountain": replace(SAND, master="10-2", dry="87796b", bright="d1c6ad", frost=.69),
    "Hot Desert Mountain": replace(SAND, master="10-2", dry="a16a3d", bright="f0c080", water=.07, frost=.25),
    "Hydrocarbon Dunes": HYDROCARBON,
    "Ethane Lowlands": ETHANE,
    "Tholin Highlands": replace(HYDROCARBON, master="10-1", dry="925b51", bright="d39d88"),
    "Cryovolcanic Fields": replace(ICE, master="11-0", dry="658797", haze="97cfe8"),
    "Nitrogen Ice Fields": replace(ICE, master="3-0", dry="9e929f", bright="ead9e5", haze="c7bcdf"),
    "Methane Frost Plains": replace(ICE, master="3-3", dry="6a849d", bright="d6e8f5"),
    "Methane Ice Mountains": replace(ICE, master="11-0", dry="6a849d", bright="d6e8f5"),
    "Ammonia Salt Flats": replace(AMMONIA, master="3-2", bright="e4e4c5"),
    "Glacial Ammonia Basin": replace(AMMONIA, master="11-0", dry="6c9a9c", water=.24),
    "Crystal Spire Fields": AMMONIA,
    "Pale Forest": replace(AMMONIA, master="10-0", dry="8a9c8a", bright="e0e4bd"),
    "Cryogenic Rifts": replace(AMMONIA, master="11-3", dry="7c7c9f", bright="d7d5eb"),
    "Ammonia Frost Fields": replace(AMMONIA, master="3-1", water=0, frost=.92),
    "Ammonia Ice Ridges": replace(AMMONIA, water=0, frost=.95),
    "Cinnabar Wastes": replace(SULPHUR, master="2-1", dry="98513f", bright="de9572"),
    "Brimstone Plains": SULPHUR,
    "Marcasite Highlands": replace(SULPHUR, master="10-2", dry="8d7954", bright="c8b282"),
    "Fumarole Maze": replace(SULPHUR, master="10-1", dry="847049", bright="d4b978"),
    "Acid Frost Fields": replace(SULPHUR, master="9-0", dry="969453", bright="eeebae", frost=.77),
    "Sulphur Frost Tundra": replace(SULPHUR, dry="a39762", bright="f0e6ac", frost=.82),
    "Sulphur Ice Mountains": replace(SULPHUR, master="11-3", dry="988c5d", bright="e9dca4", frost=.91),
    "Lava Fields": VOLCANIC,
    "Stratovolcanoes": replace(VOLCANIC, master="10-2", dry="654e49", bright="b9917a"),
    "Magma Rifts": replace(VOLCANIC, master="10-1", dry="6e3d37", bright="e98f64"),
    "Cinder Highlands": replace(VOLCANIC, master="9-2", dry="64534c", bright="b58670"),
    "Pyroclastic Fields": replace(VOLCANIC, master="8-1", dry="78675c", bright="c9a890"),
    "Regolith Plains": replace(ROCK, master="8-1", dry="766e64", bright="c2b5a4"),
    "Impact Craters": replace(ROCK, master="8-0"),
    "Boulder Fields": replace(ROCK, master="3-3", dry="71685f"),
    "Lava Tube Network": replace(ROCK, master="9-2", dry="65616b", bright="aaa4b4"),
    "Ocean": OCEAN,
    "Graben Valleys": replace(RIFT, dry="71645f", bright="c8b7a9"),
    "Volcanic Plains": replace(VOLCANIC, master="9-0", dry="936343", bright="dfac6e"),
    "Hydrocarbon Forest": replace(HYDROCARBON, master="10-3", dry="775a4c", bright="b59269"),
    "Sulphur Forest": replace(SULPHUR, master="10-3", dry="8d8246", bright="cdc87e"),
}


BODIES = {
    0: ROCK,
    1: Surface("1-2", "726b63", "bfb2a2", shape="irregular"),
    2: replace(ROCK, master="10-0", dry="867667", bright="c6ab89"),
    3: Surface("3-0", "796f76", "cbb5b4", frost=.72),
    4: Surface("4-0", "618795", "c0d5d8", shape="gas"),
    5: Surface("5-0", "916e5f", "dfbaa0", shape="gas"),
    7: Surface("7-2", "726f6b", "c0b7ad", shape="irregular"),
    8: replace(ROCK, master="8-0"),
    9: Surface("9-1", "7f8589", "c6beb0", frost=.69),
    10: replace(ROCK, master="10-0", dry="82766b", bright="bda694"),
    11: Surface("11-0", "697b84", "a3bcc3", frost=.65),
    14: Surface("14-0", "647c91", "afcfe6", frost=.90, shape="comet"),
}

# Angle in the image plane, apparent opening and radial bounds in tile pixels.
# The ringed giants live on their own sheet to leave the original tiles intact.
RINGED_GIANTS = {
    4: (-13, .39, 31, 45, "b0c8d9", "d1ad83"),
    5: (-21, .49, 32, 45, "9daebe", "c3a791"),
}


def colour(value):
    return np.array(tuple(bytes.fromhex(value)), dtype=float)


def mix(first, second, weight):
    return first * (1 - weight) + second * weight


def smoothstep(low, high, value):
    x = np.clip((value - low) / (high - low), 0, 1)
    return x * x * (3 - 2 * x)


def grid():
    axis = (np.arange(TILE) + .5 - TILE / 2) / 37.5
    x, y = np.meshgrid(axis, axis)
    radius = np.hypot(x, y)
    z = np.sqrt(np.maximum(1 - radius ** 2, 0))
    longitude = np.arctan2(x, z)
    latitude = np.arcsin(np.clip(y, -1, 1))
    face_light = np.clip(-.47 * x - .47 * y + .74 * z, 0, 1)
    return x, y, radius, z, longitude, latitude, face_light


X, Y, RADIUS, DEPTH, LONGITUDE, LATITUDE, LIGHT = grid()


def diffuse_noise(rng, factor_x, factor_y):
    """Layer band-limited waves over the sphere for coherent surface features."""
    result = np.zeros((TILE, TILE))
    for frequency, weight in [(1.6, 1), (3.5, .52), (7.2, .26), (13, .12), (24, .06)]:
        angle, phase = rng.uniform(0, np.pi * 2, 2)
        wave = LONGITUDE * np.cos(angle) * factor_x + LATITUDE * np.sin(angle) * factor_y
        result += np.cos(wave * frequency + phase) * weight
    return result


def read_master(surface):
    art = Image.open(SOURCE / f"body-{surface.master}.png").convert("RGBA")
    mask = art.getchannel("A").point(lambda value: 255 if value >= 25 else 0)
    art = art.crop(mask.getbbox())
    art.thumbnail((88, 88) if surface.shape == "comet" else (76, 76), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (TILE, TILE))
    canvas.alpha_composite(art, ((TILE - art.width) // 2, (TILE - art.height) // 2))
    return canvas


def art_fields(group, surface):
    seed = int.from_bytes(hashlib.sha256(group.encode()).digest()[:8], "big")
    rng = np.random.default_rng(seed)
    art = read_master(surface)
    pixels = np.asarray(art).astype(float)
    alpha = pixels[:, :, 3] / 255
    detail = np.asarray(art.convert("L")).astype(float) / 255
    broad = np.asarray(art.convert("L").filter(ImageFilter.GaussianBlur(4))).astype(float) / 255
    shelf = diffuse_noise(rng, 1.8, 2.2)
    elevations = shelf + .18 * diffuse_noise(rng, 6, 7)
    coast = np.quantile(elevations[alpha > .80], surface.water)
    sky = diffuse_noise(rng, 2, 5) + .4 * diffuse_noise(rng, 9, 7)
    return pixels, alpha, detail, broad, elevations, coast, sky


def surface_rgb(surface, detail, broad, elevation, coast, temperature, pressure):
    cold = (1 - temperature) ** 1.5
    heat = temperature ** 1.8
    dry = mix(mix(colour(surface.dry), colour("6890ad"), cold * .31), colour("da7747"), heat * .20)
    bright = mix(mix(colour(surface.bright), colour("c3e1f0"), cold * .49), colour("f5af79"), heat * .29)
    texture = smoothstep(.10, .87, detail)
    tint = mix(dry, bright, texture[..., None])
    brightness = .29 + .71 * np.clip(.65 * broad * 1.17 + .66 * LIGHT, 0, 1)
    lithosphere = tint * brightness[..., None] + (detail - broad)[..., None] * 66

    # Seas and ice persist in fixed places across every variant of the same group.
    if surface.water:
        water_strength = .30 + pressure * .70 if surface.water < .8 else .82 + pressure * .18
        water_mask = (1 - smoothstep(coast - .045, coast + .025, elevation)) * water_strength
        seawater = mix(colour("1e4a79"), colour("2995ac"), texture[..., None] * .88)
        shoreline = (1 - smoothstep(.025, .115, np.abs(elevation - coast))) * water_mask
        seawater = mix(seawater, colour("67b7b6"), shoreline[..., None] * .48)
        seawater *= (.57 + .43 * LIGHT)[..., None]
        lithosphere = mix(lithosphere, seawater, water_mask[..., None])
    ice_reach = .49 + .42 * temperature + (1 - surface.frost) * .22
    ice_mask = smoothstep(ice_reach - .13, ice_reach + .07, np.abs(Y + .09 * elevation))
    ice = mix(colour("86adbe"), colour("e5f2f3"), texture[..., None])
    lithosphere = mix(lithosphere, ice * brightness[..., None], (ice_mask * cold * surface.frost)[..., None])
    return lithosphere


def variant(surface, fields, temp_bin, atmosphere_bin):
    pixels, alpha, detail, broad, elevation, coast, sky = fields
    temperature, pressure = temp_bin / 3, atmosphere_bin / 3
    tint = mix(mix(colour(surface.haze), colour("a6d4fa"), (1 - temperature) * .30),
               colour("e8ad7d"), temperature * .29)
    if surface.shape == "gas":
        cold_cloud = colour("6596c2")
        hot_cloud = colour("e5a466")
        temperature_tint = mix(cold_cloud, hot_cloud, temperature)
        textured = pixels[:, :, :3] * .68 + temperature_tint * (.12 + .28 * detail[..., None])
        cloud = smoothstep(-.8, .7, sky) * detail * pressure * .37
        rgb = mix(textured, tint, cloud[..., None])
    elif surface.shape == "comet":
        ice_colour = mix(colour("99d1fb"), colour("ebc695"), temperature)
        rgb = mix(pixels[:, :, :3], ice_colour * (.37 + detail[..., None] * .63), .53)
        tail = smoothstep(-.30, .60, X - Y)
        activity = .19 + temperature * .81
        coma = .79 + pressure * .21
        alpha = alpha * mix(coma, activity, tail)
    else:
        rgb = surface_rgb(surface, detail, broad, elevation, coast, temperature, pressure)
        if surface.shape == "sphere":
            cloud = smoothstep(.05, .92, sky) * pressure ** 1.25 * .70
            haze = smoothstep(.65, 1.07, RADIUS) * pressure * .28
            cloud_colour = mix(tint, colour("eef2ee"), .65) * (.58 + .42 * LIGHT)[..., None]
            rgb = mix(rgb, cloud_colour, (cloud + haze)[..., None])
        else:
            rgb = mix(rgb, tint * (.48 + detail[..., None] * .40), pressure * .23)

    rgba = np.dstack((np.clip(rgb, 0, 255), np.clip(alpha * 255, 0, 255))).astype("uint8")
    foreground = Image.fromarray(rgba)
    if surface.shape not in {"sphere", "gas"} or not atmosphere_bin:
        return foreground
    # A narrow limb follows opacity and changes colour slowly with temperature.
    ring = np.exp(-((RADIUS - 1.007) / (.036 + .037 * pressure)) ** 2)
    haze_alpha = ring * pressure * (32 + LIGHT * 54)
    haze_rgb = np.broadcast_to(tint, (TILE, TILE, 3))
    background = Image.fromarray(np.dstack((haze_rgb, haze_alpha)).astype("uint8"))
    return Image.alpha_composite(background, foreground)


def giant_rings(planet, type_id, temperature_bin, atmosphere_bin):
    """Composite an inclined annulus behind and in front of the matching globe."""
    angle, opening, inner, outer, cold_tint, warm_tint = RINGED_GIANTS[type_id]
    samples = 3
    size = TILE * samples
    axis = (np.arange(size) + .5) / samples - TILE / 2
    x, y = np.meshgrid(axis, axis)
    tilt = np.deg2rad(angle)
    along = x * np.cos(tilt) + y * np.sin(tilt)
    across = (y * np.cos(tilt) - x * np.sin(tilt)) / opening
    radius = np.hypot(along, across)
    band = (radius - inner) / (outer - inner)

    edge = smoothstep(0, .045, band) * (1 - smoothstep(.96, 1, band))
    inner_ring = np.exp(-((band - .23) / .15) ** 2)
    main_ring = np.exp(-((band - .50) / .18) ** 4)
    outer_ring = np.exp(-((band - .83) / .11) ** 2)
    gap = 1 - .87 * np.exp(-((band - .68) / .062) ** 2)
    grain = .95 + .05 * np.cos(band * 43) + .035 * np.cos(band * 83)
    density = edge * (.26 + .32 * inner_ring + .64 * main_ring + .49 * outer_ring) * gap * grain
    temperature = temperature_bin / (BINS - 1)
    pressure = atmosphere_bin / (BINS - 1)
    tint = mix(colour(cold_tint), colour(warm_tint), temperature)
    sunlight = .86 + .14 * np.clip((-along + 6) / outer, -1, 1)
    lit = tint * sunlight[..., None] + (.15 * main_ring[..., None] + .06 * pressure) * 140

    # The near semicircle visibly crosses the globe. The far semicircle is
    # naturally blocked by the globe and dimmed toward its shadowed side.
    near = across >= 0
    shadow = .92 - .44 * smoothstep(-6, outer * .58, along) * (1 - smoothstep(0, outer * .84, -across))
    alpha = density * np.where(near, 1, shadow)
    layers = []
    for visible in (~near, near):
        rgba = np.dstack((np.clip(lit, 0, 255), np.clip(alpha * visible * 255, 0, 255))).astype("uint8")
        layers.append(Image.fromarray(rgba).resize((TILE, TILE), Image.Resampling.LANCZOS))

    globe = planet.resize((71, 71), Image.Resampling.LANCZOS)
    centre = (TILE - globe.width) // 2
    layers[0].alpha_composite(globe, (centre, centre))
    layers[0].alpha_composite(layers[1])
    return layers[0]


def terrain_key(name):
    return "terrain-" + re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")


def main():
    groups = [(terrain_key(name), surface) for name, surface in TERRAINS.items()]
    groups.extend((f"body-{type_id}", surface) for type_id, surface in BODIES.items())
    assert len(dict(groups)) == len(groups)
    DEST.mkdir(parents=True, exist_ok=True)
    manifest = []
    groups_per_sheet = GROUPS_PER_ROW ** 2
    for start in range(0, len(groups), groups_per_sheet):
        sheet_number = start // groups_per_sheet
        atlas = Image.new("RGBA", (SHEET_SIZE, SHEET_SIZE))
        for slot, (key, surface) in enumerate(groups[start:start + groups_per_sheet]):
            left = (slot % GROUPS_PER_ROW) * GROUP_SIZE
            top = (slot // GROUPS_PER_ROW) * GROUP_SIZE
            fields = art_fields(key, surface)
            for temp in range(BINS):
                for atmosphere in range(BINS):
                    atlas.alpha_composite(variant(surface, fields, temp, atmosphere),
                                          (left + atmosphere * TILE, top + temp * TILE))
            manifest.append(f"  [{json.dumps(key)}, [{sheet_number}, {left}, {top}]],")
        atlas.save(DEST / f"sheet-{sheet_number}.webp", quality=88, method=6)
    ringed_sheet = sheet_number + 1
    atlas = Image.new("RGBA", (SHEET_SIZE, SHEET_SIZE))
    for slot, type_id in enumerate(RINGED_GIANTS):
        key = f"body-{type_id}"
        surface = BODIES[type_id]
        fields = art_fields(key, surface)
        left = slot * GROUP_SIZE
        for temp in range(BINS):
            for atmosphere in range(BINS):
                planet = variant(surface, fields, temp, atmosphere)
                atlas.alpha_composite(giant_rings(planet, type_id, temp, atmosphere),
                                      (left + atmosphere * TILE, temp * TILE))
        manifest.append(f"  [{json.dumps(key + '-ringed')}, [{ringed_sheet}, {left}, 0]],")
    atlas.save(DEST / f"sheet-{ringed_sheet}.webp", quality=88, method=6)
    header = ("// Generated by tools/build_body_atlases.py. Each group contains a 4 by 4 grid.\n"
              f"export const bodyAtlasTileSize = {TILE};\n"
              f"export const bodyAtlasSheetSize = {SHEET_SIZE};\n"
              "export const bodyAtlasGroups = new Map([\n")
    INDEX.write_text(header + "\n".join(manifest) + "\n]);\n", encoding="utf-8", newline="\n")
    print(f"Baked {len(manifest)} spectra of {BINS * BINS} icons in {ringed_sheet + 1} atlases.")


if __name__ == "__main__":
    main()
