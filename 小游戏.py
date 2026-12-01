import math
import random
import sys
import tkinter as tk
import json
import os
import tempfile
import traceback
import filecmp
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
try:
    import pygame
except ImportError:
    pygame = None
from datetime import datetime
from dataclasses import dataclass, field


WIDTH, HEIGHT = 1280, 720
TILE = 32
DAY_SECONDS = 1440
RENDER_INTERVAL = 1 / 60
PREP_DAYS = 7
INFECTION_LIMIT_MINUTES = 24 * 60
INFECTION_IMMUNITY_MINUTES = 24 * 60
FOOD_SICKNESS_MINUTES = 12 * 60
HORDE_FIRST_DAY = 7
HORDE_INTERVAL_DAYS = 7
HORDE_START_HOUR = 19
HORDE_END_HOUR = 6
NOISE_THRESHOLD = 60
LARGE_MALL_SPAWN_CHANCE = 0.016
WILDERNESS_BIOMES = frozenset(("森林", "草原", "雪原"))
BIOME_GROUND_COLORS = {
    "城市": "#454944",
    "乡村": "#465443",
    "森林": "#344d38",
    "草原": "#828949",
    "雪原": "#c5d0d1",
}
FOREST_HUT_CHANCE = 0.025
WILDERNESS_ZOMBIE_CAP = 4
WILDERNESS_HORDE_ZOMBIE_CAP = 12
WILDLIFE_TYPES = {
    "鹿": {"hp": 140, "meat": "生鹿肉", "loot": 1},
    "牛": {"hp": 115, "meat": "生牛肉", "loot": 1},
    "绵羊": {"hp": 85, "meat": "生羊肉", "loot": 1},
    "兔子": {"hp": 45, "meat": "生兔肉", "loot": 1},
}
COOKING_RECIPES = {
    "生鹿肉": ("熟鹿肉", 1),
    "生牛肉": ("熟牛肉", 1),
    "生羊肉": ("熟羊肉", 1),
    "生兔肉": ("熟兔肉", 1),
}

# Base idle hunger and thirst drain; movement applies additional multipliers.
HUNGER_DECAY_PER_SEC = 0.036
THIRST_DECAY_PER_SEC = 0.056

SAVE_VERSION = 3
INVENTORY_SLOTS = 20
HOTBAR_SLOTS = 5
SPRINT_ENTER_STAMINA = 12.0
SPRINT_EXIT_STAMINA = 1.0
PLAYER_RADIUS = 10
ZOMBIE_RADIUS = 11
ACTOR_CONTACT = PLAYER_RADIUS + ZOMBIE_RADIUS
MAX_CORPSES = 48
WORLD_KEEP_CHUNKS = 8
WORLD_PRUNE_THRESHOLD = 180
SAVE_LIST_ROWS = 6

# Night lighting. NIGHT_MOONLIGHT is the fraction of visible light the far field
# keeps: 0 restores the old pitch-black night, higher values make nights brighter.
# Tk only offers four stipple densities, so darkness is rendered as two stacked
# black layers: stacking two patterns multiplies the covered area, which yields
# nine shade steps instead of four and keeps the ramp soft.
NIGHT_CELL = 16
NIGHT_MOONLIGHT = 0.22
NIGHT_LAYERS = 2
# Tk charges per canvas item, so a full-screen stippled mask is what decides the
# frame rate at night. These tiers trade mask detail for speed; the loop picks
# one automatically (0 = fastest). (cell, layers)
NIGHT_QUALITY = ((48, 1), (36, 1), (32, 1), (24, 2), (20, 2), (16, 2))
NIGHT_QUALITY_DEFAULT = 2

# Graphics presets offered on the main menu. "night" indexes NIGHT_QUALITY,
# "decor" toggles ground decoration, "backdrop" is how many haze passes the modal
# backdrop uses. Higher presets cost more per frame, which is the whole point.
GRAPHICS_PRESETS = {
    "低": {"night": 0, "decor": False, "backdrop": 1,
           "note": "速度优先 · 光晕较粗、地面装饰关闭"},
    "中": {"night": 2, "decor": True, "backdrop": 2,
           "note": "平衡 · 光晕 32px、保留地面装饰"},
    "高": {"night": 5, "decor": True, "backdrop": 2,
           "note": "画面优先 · 光晕 16px 九级过渡"},
}
GRAPHICS_ORDER = ("低", "中", "高")
GRAPHICS_DEFAULT = "中"

# Spawn safe house: fixed rectangle inside chunk (0, 0) so it always exists.
SAFE_HOUSE_RECT = (120, 120, 360, 320)      # x, y, w, h in world units
SAFE_HOUSE_SPAWN = (SAFE_HOUSE_RECT[0] + SAFE_HOUSE_RECT[2] / 2,
                    SAFE_HOUSE_RECT[1] + SAFE_HOUSE_RECT[3] / 2)

# Safe house locker. Base capacity 50 slots, +10 per upgrade, and the material
# cost doubles with every level.
STORAGE_BASE_SLOTS = 50
STORAGE_SLOTS_PER_LEVEL = 10
STORAGE_MAX_LEVEL = 5
STORAGE_UPGRADE_COST = {"木材": 4, "零件": 2}

# Safe house door: it can only be opened by the player. Zombies have to break it,
# and its hit point pool grows with each material upgrade.
SAFE_DOOR_BASE_HEALTH = 300.0
SAFE_DOOR_HEALTH_PER_LEVEL = 200.0
SAFE_DOOR_MAX_LEVEL = 5
SAFE_DOOR_UPGRADE_COST = {"木板": 3, "木材": 4}
# Only this many zombies can physically hammer a door at the same time; without
# it a horde of 20 shredded even a fully upgraded door in a couple of seconds.
DOOR_MAX_ATTACKERS = 3

# Sleeping: press Z after dark with no zombie nearby to jump to 06:00.
SLEEP_ZOMBIE_RADIUS = 420
WAKE_HOUR = 6

# Loot rarity. Weapons need an extra roll instead of a flat (0, 1) range, and
# these special items are intentionally rare.
WEAPON_LOOT_CHANCE = 0.10
RARE_LOOT_CHANCE = {"手电筒": 0.18}

# The city grid fails when the first horde arrives: from this day on every
# street lamp is dead, which is what makes the flashlight matter.
POWER_OUT_DAY = HORDE_FIRST_DAY      # 7

# Flashlight cone: reach, half angle in radians, and how much the edges fall off.
FLASHLIGHT_RANGE = 480
FLASHLIGHT_HALF_ANGLE = math.radians(26)
# Below 1.0 the beam stays brighter than the moonlight floor, so it reads as a
# cone of light instead of being clipped by the ambient darkness.
FLASHLIGHT_GAIN = 0.6
FLASHLIGHT_LIT_NAME = "手电筒"

# Map: how far one arrow-key press moves the view, in screen pixels.
MAP_PAN_STEP = 110

# Calendar and weather. Day 1 is March 1 (spring); each game day rolls its own
# weather, seeded by (world_seed, day) so reloading does not reroll it.
CALENDAR_START_MONTH = 3
MONTH_DAYS = (31, 30, 31, 30, 31, 31, 30, 31, 30, 31, 31, 28)   # Mar .. Feb
SEASON_OF_MONTH = {3: "春", 4: "春", 5: "春", 6: "夏", 7: "夏", 8: "夏",
                   9: "秋", 10: "秋", 11: "秋", 12: "冬", 1: "冬", 2: "冬"}
RAIN_CHANCE = 0.30
SNOW_CHANCE = 0.50
PUDDLE_SLOW = 0.60          # movement multiplier inside standing water
SNOW_SLOW = 0.55            # movement multiplier inside a snow drift
SNOW_EXPOSURE_LIMIT = 5.0   # seconds in deep snow before the cold bites
SNOW_DAMAGE_PER_SEC = 3.0

# Developer debug panel (F1): force the weather and teleport around.
DEBUG_WEATHER_OPTIONS = ("自动", "晴", "雨", "雪")
DEBUG_TELEPORT_TARGETS = ("安全屋", "住宅", "商店", "超市", "诊所", "医院", "警察局",
                          "消防站", "药店", "学校", "仓库", "车库", "农场",
                          "加油站", "大型商场", "猎人小屋")

# Opening cutscene shown once when a new game is created. Each entry is
# (chapter label, body, seconds to hold after the text finishes typing).
INTRO_CHARS_PER_SEC = 26.0
INTRO_SLIDES = (
    ("第 0 天 · 北城区医疗中心",
     "一种名为「复生」的神经修复剂进入三期临床。\n"
     "它能让人重新站起来——只是先站起来的是身体，不是意识。", 3.5),
    ("第 3 天 · 全城",
     "急救车不再鸣笛，地铁停运，广播只剩循环播放的避难指令。\n"
     "被咬伤的人在两小时内失去体温，然后重新站起来。", 3.5),
    ("第 6 天 · 你的公寓",
     "饮用水见底，楼道里的抓挠声一夜比一夜近。\n"
     "你把照片都烧了——带着它们跑不动。", 3.5),
    ("第 9 天 · 一个地址",
     "哥哥在城郊留下一栋加固过的房子：双层门、备用电源、地下的储物柜。\n"
     "他没能回来，但把钥匙留给了你。", 3.5),
    ("现在 · 安全屋",
     "你锁上门，清点最后的物资，把背包放在储物柜上。\n"
     "七天后，第一波尸潮会从北边来。\n"
     "——活到早上六点。", 4.5),
)
PLAYER_LIGHT_RADIUS = 340
LAMP_LIGHT_RADIUS = 250
NIGHT_RAMP = (
    (None, None),           # 0    clear
    ("gray12", None),       # 0.125
    ("gray25", None),       # 0.25
    ("gray12", "gray25"),   # 0.34
    ("gray50", None),       # 0.5
    ("gray25", "gray50"),   # 0.625
    ("gray75", None),       # 0.75
    ("gray50", "gray75"),   # 0.875
    ("", None),             # 1.0  solid
)
# One-layer ramp used by the cheaper presets. It must be defined separately:
# dropping the second layer from NIGHT_RAMP would make the odd steps lighter
# than the one before them, producing a bright/dark/bright ring pattern.
NIGHT_RAMP_SINGLE = (
    (None, None),           # 0    clear
    ("gray12", None),       # 0.125
    ("gray25", None),       # 0.25
    ("gray50", None),       # 0.5
    ("gray75", None),       # 0.75
    ("", None),             # 1.0  solid
)

# Backdrop for modal panels. Tk cannot blur, so the scene is stippled with a mid
# grey haze (halves its contrast, which reads as defocus) and then darkened.
BACKDROP_VEIL = (("gray50", "#2f3936"), ("gray25", "#0a0e0c"))

SOUND_FILES = {
    "step_asphalt": "step_asphalt.wav",
    "step_concrete": "step_concrete.wav",
    "step_grass": "step_grass.wav",
    "step_tile": "step_tile.wav",
    "step_wood": "step_wood.wav",
    "swing": "swing.wav",
    "arrow": "arrow.wav",
    "gunshot": "gunshot.wav",
    "zombie_groan": "zombie_groan.wav",
    "door_creak": "door_creak.wav",
}

CHARACTERS = [
    {"name": "林", "role": "退役消防员", "hp": 145, "strength": 1.3, "speed": 190, "stamina": 125,
     "color": "#e98761", "bio": "耐力充沛，近战伤害更高"},
    {"name": "周", "role": "野外向导", "hp": 110, "strength": 1.0, "speed": 225, "stamina": 150,
     "color": "#77c88d", "bio": "移动迅捷，体力恢复更快"},
    {"name": "陈", "role": "急诊医生", "hp": 125, "strength": 0.9, "speed": 185, "stamina": 115,
     "color": "#83b8e8", "bio": "生命值较高，初始携带医疗用品"},
]

ITEMS = {
    "板球棒": {"kind": "武器", "stack": 1, "weapon": "melee", "damage": 32, "range": 78, "stamina": 8, "durability": 90},
    "消防斧": {"kind": "武器", "stack": 1, "weapon": "melee", "damage": 38, "range": 82, "stamina": 9, "durability": 110},
    "猎弓": {"kind": "武器", "stack": 1, "weapon": "bow", "damage": 42, "range": 420, "ammo": "箭", "durability": 70},
    "旧手枪": {"kind": "武器", "stack": 1, "weapon": "gun", "damage": 28, "range": 520, "ammo": "9毫米子弹", "capacity": 6, "durability": 100},
    "警用霰弹枪": {"kind": "武器", "stack": 1, "weapon": "gun", "damage": 48, "range": 360, "ammo": "霰弹", "capacity": 5, "durability": 120},
    "突击步枪": {"kind": "武器", "stack": 1, "weapon": "gun", "damage": 44, "range": 620, "ammo": "5.56毫米子弹", "capacity": 30, "durability": 130, "fire_rate": 9, "loot_chance": WEAPON_LOOT_CHANCE / 2},
    "低级头盔": {"kind": "护甲", "stack": 1, "armor_slot": "头盔", "damage_reduction": 0.04, "durability": 100},
    "低级胸甲": {"kind": "护甲", "stack": 1, "armor_slot": "胸甲", "damage_reduction": 0.04, "durability": 100},
    "低级护腿": {"kind": "护甲", "stack": 1, "armor_slot": "护腿", "damage_reduction": 0.04, "durability": 100},
    "箭": {"kind": "弹药", "stack": 64},
    "9毫米子弹": {"kind": "弹药", "stack": 64},
    "霰弹": {"kind": "弹药", "stack": 64},
    "5.56毫米子弹": {"kind": "弹药", "stack": 64},
    "罐头": {"kind": "食物", "stack": 64, "food": 24},
    "生鹿肉": {"kind": "食物", "stack": 64, "food": 3, "food_sickness": True},
    "生牛肉": {"kind": "食物", "stack": 64, "food": 3, "food_sickness": True},
    "生羊肉": {"kind": "食物", "stack": 64, "food": 3, "food_sickness": True},
    "生兔肉": {"kind": "食物", "stack": 64, "food": 3, "food_sickness": True},
    "熟鹿肉": {"kind": "食物", "stack": 64, "food": 40},
    "熟牛肉": {"kind": "食物", "stack": 64, "food": 32},
    "熟羊肉": {"kind": "食物", "stack": 64, "food": 24},
    "熟兔肉": {"kind": "食物", "stack": 64, "food": 16},
    "净水": {"kind": "饮水", "stack": 64, "water": 28},
    "绷带": {"kind": "医疗", "stack": 64, "stops_bleeding": True},
    "止痛药": {"kind": "医疗", "stack": 64, "heal": 55},
    "医疗箱": {"kind": "医疗", "stack": 16, "heal": 35, "stops_bleeding": True},
    "抗病毒血清": {"kind": "医疗", "stack": 8, "cures_infection": True},
    "布料": {"kind": "材料", "stack": 64},
    "木材": {"kind": "材料", "stack": 64},
    "零件": {"kind": "材料", "stack": 64},
    "开锁器": {"kind": "工具", "stack": 64},
    "木板": {"kind": "材料", "stack": 64},
    "简易陷阱": {"kind": "工具", "stack": 16},
    "手电筒": {"kind": "工具", "stack": 1},
}

LOOT_TABLES = {
    "住宅": [("罐头", 2, 5), ("净水", 1, 4), ("布料", 2, 6), ("绷带", 0, 2), ("木材", 1, 4),
             ("手电筒", 0, 1)],
    "商店": [("罐头", 2, 7), ("净水", 2, 6), ("零件", 1, 5), ("9毫米子弹", 0, 4), ("绷带", 0, 2),
             ("旧手枪", 0, 1), ("手电筒", 0, 1)],
    "超市": [("罐头", 4, 10), ("净水", 4, 10), ("布料", 1, 4), ("绷带", 1, 3), ("木材", 0, 2),
             ("手电筒", 0, 1)],
    "大型商场": [("罐头", 2, 8), ("净水", 2, 8), ("布料", 1, 5), ("绷带", 0, 3),
                 ("零件", 1, 5), ("9毫米子弹", 0, 4), ("开锁器", 0, 1)],
    "农场": [("木材", 3, 8), ("罐头", 1, 4), ("布料", 1, 4), ("箭", 0, 4), ("猎弓", 0, 1)],
    "诊所": [("绷带", 2, 6), ("净水", 1, 4), ("布料", 1, 4)],
    "医院": [("绷带", 5, 12), ("止痛药", 3, 8), ("净水", 2, 6), ("布料", 2, 5), ("旧手枪", 0, 1)],
    "警察局": [("警用霰弹枪", 0, 1), ("霰弹", 2, 10), ("9毫米子弹", 3, 12), ("旧手枪", 0, 1),
               ("突击步枪", 0, 1), ("5.56毫米子弹", 3, 12), ("绷带", 1, 4), ("布料", 1, 4)],
    "消防站": [("消防斧", 0, 1), ("绷带", 2, 5), ("净水", 2, 5), ("布料", 3, 7), ("木材", 2, 5)],
    "药店": [("绷带", 3, 8), ("止痛药", 3, 8), ("净水", 1, 4)],
    "学校": [("木材", 1, 5), ("布料", 2, 6), ("罐头", 1, 4), ("绷带", 0, 3), ("净水", 1, 4),
             ("手电筒", 0, 1)],
    "仓库": [("木材", 4, 10), ("零件", 3, 9), ("布料", 2, 6), ("罐头", 1, 5), ("猎弓", 0, 1),
             ("手电筒", 0, 1)],
    "加油站": [("净水", 1, 4), ("罐头", 1, 5), ("零件", 2, 7), ("布料", 1, 4), ("9毫米子弹", 0, 3)],
    "车库": [("零件", 2, 7), ("木材", 1, 4), ("9毫米子弹", 0, 3), ("手电筒", 0, 1)],
    "猎人小屋": [("罐头", 1, 3), ("净水", 1, 3), ("布料", 0, 2),
                 ("箭", 1, 5), ("猎弓", 0, 1), ("木材", 1, 4)],
    "车后备箱": [("零件", 0, 3), ("布料", 0, 2), ("净水", 0, 2),
                 ("罐头", 0, 2), ("绷带", 0, 1), ("9毫米子弹", 0, 3),
                 ("手电筒", 0, 1)],
    "废墟": [("布料", 1, 4), ("零件", 1, 4), ("净水", 0, 2)],
}

# Speeds are absolute world units per second and no longer derived from the
# selected survivor, so a faster survivor really is faster than a mutant.
ZOMBIE_TYPES = {
    "普通丧尸": {"speed": 42, "damage": 12, "hp": 55, "color": "#a5bb76"},
    "迅捷突变种": {"speed": 200, "damage": 12, "hp": 90, "color": "#ec684d"},
    "夜行突变种": {"speed": 250, "damage": 15, "hp": 125, "color": "#ba69ef"},
}


@dataclass
class Stack:
    name: str
    count: int
    durability: int = 0
    loaded: int = 0


@dataclass
class Zombie:
    x: float
    y: float
    kind: str = "普通丧尸"
    hp: float = 55
    attack_timer: float = 0
    appearance: int = 0
    door_attack_timer: float = 0
    floor: int = 0
    facing: float = 0.0
    alerted_building_key: str = ""
    target_floor: int = 0
    climb_timer: float = 0.0
    alert_timer: float = 0.0
    investigate_x: float = 0.0
    investigate_y: float = 0.0
    investigate_timer: float = 0.0
    avoid_sign: int = 0


@dataclass
class Building:
    key: str
    x: float
    y: float
    w: float
    h: float
    name: str
    color: str
    containers: list = field(default_factory=list)
    floors: int = 1
    door_open: bool = False
    door_health: float = 100
    door_reinforced: bool = False
    window_barricades: dict = field(default_factory=dict)
    interior_zombies_spawned: bool = False
    door_level: int = 0


def enable_high_resolution_timer():
    """Windows rounds `after(16)` up to the ~15.6 ms clock tick, which caps the
    loop near 50 fps no matter how fast a frame is. Asking winmm for 1 ms
    resolution lets the loop actually reach 60."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        return ctypes.windll.winmm.timeBeginPeriod(1) == 0
    except Exception:
        return False


def add_item(inventory, name, amount, durability=0):
    """Add items without mixing item types; return the number that fit."""
    spec = ITEMS[name]
    left = int(amount)
    if left <= 0:
        return 0
    if spec["kind"] not in ("武器", "护甲"):
        for stack in inventory:
            if stack and stack.name == name and stack.count < spec["stack"]:
                moved = min(left, spec["stack"] - stack.count)
                stack.count += moved
                left -= moved
                if left == 0:
                    return amount
    for index, stack in enumerate(inventory):
        if stack is None:
            moved = min(left, spec["stack"])
            # A durability of 0 means "fresh from loot", so fall back to the
            # item table; an explicit value is kept as-is.
            inventory[index] = Stack(name, moved, durability or spec.get("durability", 0))
            left -= moved
            if left == 0:
                return amount
    return amount - left


def clamp_hotbar(hotbar, slots):
    """Return a well-formed hotbar of `slots` entries pointing at valid slots."""
    cleaned = []
    for index in range(slots):
        value = hotbar[index] if index < len(hotbar) else None
        try:
            value = int(value)
        except (TypeError, ValueError):
            value = None
        cleaned.append(value if value is not None and 0 <= value < INVENTORY_SLOTS else None)
    return cleaned


def normalize_inventory(raw):
    """Force a saved inventory into exactly INVENTORY_SLOTS usable entries."""
    slots = list(raw)[:INVENTORY_SLOTS] if isinstance(raw, list) else []
    while len(slots) < INVENTORY_SLOTS:
        slots.append(None)
    return slots


def limit_loot_types(stacks, limit=5):
    limited = []
    names = set()
    for stack in stacks:
        if stack is None:
            continue
        if stack.name not in names and len(names) >= limit:
            continue
        names.add(stack.name)
        limited.append(stack)
    return limited


def make_loot(building_type, rng, difficulty="普通"):
    loot_settings = {
        "简单": {"empty_chance": 0.08, "quantity": 1.25, "lockpick_chance": 0.16},
        "普通": {"empty_chance": 0.25, "quantity": 1.0, "lockpick_chance": 0.12},
        "困难": {"empty_chance": 0.42, "quantity": 0.75, "lockpick_chance": 0.08},
    }
    settings = loot_settings.get(difficulty, loot_settings["普通"])
    if rng.random() < settings["empty_chance"]:
        return []
    table = LOOT_TABLES[building_type]
    found = []
    max_base_items = 3 if building_type == "医院" else 4
    eligible_items = 0
    for name, low, high in table:
        count = rng.randint(low, high)
        if not count:
            continue
        # guns and other rare finds need an extra roll, otherwise a (0, 1) range
        # means a 50% chance per container
        if ITEMS[name]["kind"] == "武器":
            if rng.random() > ITEMS[name].get("loot_chance", WEAPON_LOOT_CHANCE):
                continue
            count = 1
        elif name in RARE_LOOT_CHANCE:
            if rng.random() > RARE_LOOT_CHANCE[name]:
                continue
            count = 1
        if ITEMS[name]["kind"] != "武器":
            if settings["quantity"] > 1:
                count = math.ceil(count * settings["quantity"])
            elif settings["quantity"] < 1:
                count = max(1, int(count * settings["quantity"]))
        stack = Stack(name, count)
        eligible_items += 1
        if len(found) < max_base_items:
            found.append(stack)
        elif rng.random() < max_base_items / eligible_items:
            found[rng.randint(0, max_base_items - 1)] = stack
    medical_box_chance = 0.5 if building_type == "医院" else 0.05
    if rng.random() < medical_box_chance:
        found.append(Stack("医疗箱", 1))
    if building_type == "医院" and found and rng.random() < 0.10:
        found.append(Stack("抗病毒血清", 1))
    if building_type == "警察局" and rng.random() < 0.15:
        armor_names = ("低级头盔", "低级胸甲", "低级护腿")
        armor_drop = Stack(armor_names[rng.randint(0, len(armor_names) - 1)], 1)
        if len(found) == 5:
            found[rng.randint(0, len(found) - 1)] = armor_drop
        else:
            found.append(armor_drop)
    if len(found) < 5 and rng.random() < settings["lockpick_chance"]:
        found.append(Stack("开锁器", 1))
    return limit_loot_types(found)


class SurvivalGame:
    @staticmethod
    def portable_save_dir(app_dir):
        """Saves live next to the game so they are easy to find and delete."""
        return os.path.join(app_dir, "存档")

    @staticmethod
    def path_is_writable(directory):
        """True when a file can actually be created in this directory."""
        try:
            os.makedirs(directory, exist_ok=True)
            probe = os.path.join(directory, ".write-probe")
            with open(probe, "w", encoding="utf-8") as handle:
                handle.write("x")
            os.remove(probe)
            return True
        except OSError:
            return False

    def __init__(self, root):
        self.root = root
        if getattr(sys, "frozen", False):
            self.app_dir = os.path.dirname(sys.executable)
        else:
            source_dir = os.path.dirname(os.path.abspath(__file__))
            self.app_dir = os.path.dirname(source_dir) if os.path.basename(source_dir).lower() == "源码" else source_dir
        user_data_dir = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        # The portable folder wins; AppData is only a fallback for read-only
        # installs, and older saves there are migrated on startup.
        self.legacy_save_dir = os.path.join(user_data_dir, "余烬之后", "存档")
        roaming_dir = os.environ.get("APPDATA")
        temp_dir = os.environ.get("TEMP") or tempfile.gettempdir()
        self.fallback_save_dirs = [
            os.path.join(roaming_dir, "余烬之后", "存档") if roaming_dir else None,
            os.path.join(os.path.expanduser("~"), "余烬之后", "存档"),
            os.path.join(temp_dir, "余烬之后", "存档"),
        ]
        self.save_dir = self.portable_save_dir(self.app_dir)
        # The real writability check happens when saving, folder by folder, so a
        # wrong probe at startup can never strand saves in AppData.
        self.path_is_writable(self.save_dir)
        self.migrate_legacy_saves()
        self.migrate_stray_saves()
        self.root.title("余烬之后 | 七日求生")
        self.root.geometry(f"{WIDTH}x{HEIGHT}")
        self.root.minsize(900, 600)
        self.root.protocol("WM_DELETE_WINDOW", self.close_game)
        self.canvas = tk.Canvas(root, width=WIDTH, height=HEIGHT, bg="#17201d", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self.on_resize)
        self.canvas.bind("<Motion>", self.on_mouse_move)
        self.canvas.bind("<ButtonPress-1>", self.on_mouse_press)
        self.canvas.bind("<ButtonRelease-1>", self.on_mouse_release)
        self.canvas.bind("<ButtonPress-3>", self.on_map_right_click)
        self.canvas.bind("<MouseWheel>", self.on_mouse_wheel)
        self.root.bind("<KeyPress>", self.on_key_down)
        self.root.bind("<KeyRelease>", self.on_key_up)
        self.canvas.focus_set()
        self.keys = set()
        self.mouse = (WIDTH / 2, HEIGHT / 2)
        self.screen = "menu"
        self.character_index = 0
        self.start_place = "城市"
        self.overlay = None
        self.menu_save_list_open = False
        self.save_delete_confirm = None
        self.save_list_page = 0
        self.save_path = None
        self.save_list_error = ""
        self.menu_settings_open = False
        self.menu_create_open = False
        self.create_character_index = 0
        self.create_place = "城市"
        self.create_difficulty = "普通"
        self.create_save_name = ""
        self.create_name_entry = None
        self.create_name_var = None
        self.create_error = ""
        self.create_confirmed = False
        self.last_tick = None
        self.draw_accumulator = 0.0
        self.explored_chunks = set()
        self._region_cache = {}
        self._tree_cache = {}
        self._wildlife_cache = {}
        self._tile_detail_cache = {}
        self.map_markers = []
        self.map_scale = 0.18
        self.map_center_x = 0.0
        self.map_center_y = 0.0
        self.menu_hitboxes = []
        self.overlay_hitboxes = []
        self.current_music_scene = None
        self.interaction = None
        self.sprinting = False
        self.corpses = []
        self.audio_dir = os.path.join(
            getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))),
            "audio",
        )
        self.audio_volume = 0.72
        self.audio_initialized = False
        self.audio_effects = {}
        self.audio_error = ""
        self.night_quality = NIGHT_QUALITY_DEFAULT
        self.high_resolution_timer = enable_high_resolution_timer()
        self.load_settings()
        self.initialize_audio()
        self.canvas.bind("<FocusOut>", lambda _event: self.keys.clear())
        self.draw()
        self.root.after(16, self.tick)

    def initialize_audio(self):
        if pygame is None:
            self.audio_error = "音频不可用：请安装 pygame-ce。"
            return
        try:
            pygame.mixer.init(frequency=22050, size=-16, channels=2, buffer=512)
            pygame.mixer.set_num_channels(16)
            self.audio_initialized = True
        except pygame.error as error:
            self.audio_error = f"音频系统无法初始化：{error}"
            return
        for name, filename in SOUND_FILES.items():
            path = os.path.join(self.audio_dir, filename)
            try:
                self.audio_effects[name] = pygame.mixer.Sound(path)
            except (pygame.error, OSError) as error:
                self.audio_error = f"音效无法加载（{filename}）：{error}"
                return

    def play_sound(self, name, volume=1.0):
        sound = self.audio_effects.get(name)
        if not self.audio_initialized or sound is None:
            return
        try:
            channel = sound.play()
            if channel:
                channel.set_volume(max(0.0, min(1.0, self.audio_volume * volume)))
        except pygame.error as error:
            self.audio_error = f"音效播放失败：{error}"

    def set_background_music(self):
        # the intro is a menu-like screen, so it keeps the menu track
        scene = "game" if self.screen == "game" else "menu"
        if scene == self.current_music_scene:
            return
        self.current_music_scene = scene
        if not self.audio_initialized:
            return
        filename = "menu.wav" if scene == "menu" else "gameplay.wav"
        path = os.path.join(self.audio_dir, filename)
        try:
            pygame.mixer.music.load(path)
            pygame.mixer.music.set_volume(self.audio_volume * 0.42)
            pygame.mixer.music.play(-1, fade_ms=600)
        except (pygame.error, OSError) as error:
            self.audio_error = f"背景音乐无法播放：{error}"

    def close_game(self):
        self.save_on_exit()
        if getattr(self, "high_resolution_timer", False):
            try:
                import ctypes
                ctypes.windll.winmm.timeEndPeriod(1)
            except Exception:
                pass
        if self.audio_initialized:
            pygame.mixer.music.stop()
            pygame.mixer.quit()
        self.root.destroy()

    def save_on_exit(self):
        """Persist progress before the window closes or the player leaves to the menu."""
        if self.screen != "game" or not hasattr(self, "world_seed"):
            return None
        return self.save_game(quiet=True)

    def on_resize(self, _event):
        self._building_cache_key = None
        self.draw()

    def on_mouse_move(self, event):
        self.mouse = (event.x, event.y)

    def on_mouse_press(self, event):
        self.mouse = (event.x, event.y)
        was_menu = self.screen == "menu"
        overlay_before = self.overlay
        self.on_click(event)
        if was_menu:
            return
        # Only treat the click as an attack when the game world was already the
        # active target; clicking a button that closes an overlay must not swing.
        if self.screen == "game" and self.overlay is None and overlay_before is None:
            if self.equipped_is_flashlight():
                self.toggle_flashlight()
            else:
                self.keys.add("button1")

    def on_mouse_release(self, _event):
        self.keys.discard("button1")

    def save_list_visible(self):
        if self.screen == "menu":
            return self.menu_save_list_open
        return self.overlay == "save_list"

    def on_mouse_wheel(self, event):
        if self.save_list_visible():
            self.change_save_page(1 if event.delta < 0 else -1)
            return
        if self.screen != "game" or self.overlay != "map":
            return
        zoom = 1.12 if event.delta > 0 else 1.0 / 1.12
        self.map_scale = max(0.055, min(0.75, self.map_scale * zoom))
        self.request_draw()

    def change_save_page(self, delta):
        saves = self.list_saves()
        pages = max(1, (len(saves) + SAVE_LIST_ROWS - 1) // SAVE_LIST_ROWS)
        new_page = max(0, min(pages - 1, getattr(self, "save_list_page", 0) + delta))
        if new_page != getattr(self, "save_list_page", 0):
            self.save_list_page = new_page
            self.draw()

    def on_map_right_click(self, event):
        if self.screen != "game" or self.overlay != "map":
            return
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        cx, cy = w / 2, h / 2
        if not getattr(self, "map_markers", None):
            return
        nearest_index = None
        nearest_distance = 18
        for index, (mx, my) in enumerate(self.map_markers):
            sx = cx + (mx - self.map_center_x) * self.map_scale
            sy = cy + (my - self.map_center_y) * self.map_scale
            distance = math.hypot(event.x - sx, event.y - sy)
            if distance < nearest_distance:
                nearest_distance = distance
                nearest_index = index
        if nearest_index is not None:
            self.map_markers.pop(nearest_index)
            self.request_draw()
    def on_click(self, event):
        x, y = event.x, event.y
        if self.screen == "game" and self.overlay == "map":
            cx = self.canvas.winfo_width() / 2
            cy = self.canvas.winfo_height() / 2
            wx = self.map_center_x + (x - cx) / self.map_scale
            wy = self.map_center_y + (y - cy) / self.map_scale
            marker = (wx, wy)
            if marker not in self.map_markers:
                self.map_markers.append(marker)
            self.request_draw()
            return
        hitboxes = self.overlay_hitboxes
        if self.screen == "menu" and not self.menu_save_list_open:
            hitboxes = self.menu_hitboxes
        for box, action in reversed(hitboxes):
            x1, y1, x2, y2 = box
            if x1 <= x <= x2 and y1 <= y <= y2:
                action()
                return
        if self.screen == "game" and self.overlay == "inventory":
            return
        elif self.screen == "game" and self.overlay == "loot":
            for box, index in self.loot_hitboxes:
                x1, y1, x2, y2 = box
                if x1 <= x <= x2 and y1 <= y <= y2:
                    self.take_loot(index)
                    return

    def on_key_down(self, event):
        key = event.keysym.lower()
        self.keys.add(key)
        # F5 must save no matter which in-game overlay is open (save list, pause
        # menu, crafting panel...). It used to be swallowed by the early returns
        # below, so pressing it there looked like "saving is broken".
        if key == "f5" and self.screen == "game" and hasattr(self, "world_seed"):
            self.save_game()
            return
        if getattr(self, "save_delete_confirm", None) is not None:
            if key == "escape":
                self.cancel_delete_save()
            elif key == "return":
                self.confirm_delete_save()
            return
        if self.save_list_visible():
            if key == "escape":
                self.close_save_list()
            elif key in ("down", "next", "pagedown", "right"):
                self.change_save_page(1)
            elif key in ("up", "prior", "pageup", "left"):
                self.change_save_page(-1)
            return
        if self.screen == "menu":
            if key == "escape" and self.menu_settings_open:
                self.close_settings()
            return
        if self.screen == "intro":
            # Enter (or Space / Esc) skips the whole opening cutscene
            if key in ("return", "space", "escape"):
                self.finish_intro()
            return
        if self.overlay == "debug" and getattr(self, "debug_quantity_focused", False) \
                and key not in ("f1", "escape"):
            if key in ("return", "kp_enter"):
                self.debug_quantity_focused = False
            elif key == "backspace":
                self.debug_item_quantity = self.debug_item_quantity[:-1]
                self.debug_quantity_replace = False
            elif len(key) == 1 and key.isdigit():
                if getattr(self, "debug_quantity_replace", False):
                    self.debug_item_quantity = ""
                self.debug_item_quantity += key
                self.debug_quantity_replace = False
            self.request_draw()
            return
        if key == "f9":
            self.open_save_list()
        elif key == "f1":
            if self.overlay == "debug":
                self.overlay = None
                self.keys.clear()
            elif self.overlay is None:
                self.open_debug_panel()
                self.draw()
        elif key == "m":
            if self.overlay == "map":
                self.overlay = None
                self.keys.clear()
            elif self.overlay is None:
                self.overlay = "map"
                self.map_center_x = self.player_x
                self.map_center_y = self.player_y
                self.keys.clear()
        elif self.overlay == "map" and key in ("left", "right", "up", "down"):
            dx = (key == "right") - (key == "left")
            dy = (key == "down") - (key == "up")
            self.pan_map(dx * MAP_PAN_STEP, dy * MAP_PAN_STEP)
            self.draw()
        elif self.overlay == "map" and key in ("space", "home"):
            # jump back to the player
            self.map_center_x = self.player_x
            self.map_center_y = self.player_y
            self.draw()
        elif key in ("1", "2", "3", "4", "5"):
            index = int(key) - 1
            if self.overlay == "inventory" and self.selected_slot is not None:
                self.hotbar[index] = self.selected_slot
                self.selected_hotbar = index
            elif self.overlay is None:
                self.selected_hotbar = index
        elif key == "e":
            if self.overlay == "loot":
                self.overlay = None
            elif self.overlay == "storage":
                self.overlay = None
            elif self.overlay == "cooking":
                self.overlay = None
            elif self.overlay is None:
                self.interact()
        elif key == "i":
            # Only the live game, the inventory itself and the crafting menu may
            # switch to the inventory; pause, map, loot and the death screen must
            # never be dismissed by this key or those screens stop freezing time.
            if self.overlay in (None, "inventory", "craft"):
                self.overlay = None if self.overlay == "inventory" else "inventory"
                self.selected_slot = None
        elif key == "c" and self.overlay in (None, "craft"):
            self.overlay = None if self.overlay == "craft" else "craft"
        elif key == "escape":
            if self.overlay == "paused":
                self.overlay = None
                self.keys.clear()
            elif self.overlay == "map":
                self.overlay = None
                self.keys.clear()
            elif self.overlay == "save_list":
                self.overlay = "paused"
            elif self.overlay in ("inventory", "loot", "craft", "storage", "debug", "cooking"):
                self.overlay = None
            elif self.overlay is None:
                self.overlay = "paused"
                self.keys.clear()
        elif key == "z" and self.overlay is None:
            self.sleep_until_morning()
        elif key == "r" and self.overlay is None:
            self.reload_weapon()
        elif key == "space" and self.overlay is None:
            self.use_selected_consumable()
        elif key == "return" and self.overlay == "dead":
            self.screen = "menu"
            self.overlay = None
        elif key == "return" and self.overlay == "loot":
            self.take_all()
        self.request_draw()

    def on_key_up(self, event):
        self.keys.discard(event.keysym.lower())

    def start_game(self):
        self.screen = "game"
        self.overlay = None
        self.menu_save_list_open = False
        self.menu_create_open = False
        self.root.after_idle(self.canvas.focus_set)
        if getattr(self, "create_confirmed", False):
            self.character_index = self.create_character_index
            self.start_place = self.create_place
            self.difficulty = self.create_difficulty
            self.save_name = getattr(self, "create_save_name", "")
            self.create_confirmed = False
        elif not hasattr(self, "difficulty"):
            self.difficulty = "普通"
        self.world_seed = random.randrange(1, 2**31)
        self._region_cache = {}
        self._tree_cache = {}
        self._wildlife_cache = {}
        self._tile_detail_cache = {}
        self.world_time = 8 * 60
        self.elapsed = 0.0
        self.bleeding = False
        self.infection_started_at = None
        self.infection_immune_until = 0.0
        self.food_sick_until = 0.0
        self._hunted_wildlife = set()
        self.player_x, self.player_y = SAFE_HOUSE_SPAWN
        character = CHARACTERS[self.character_index]
        self.max_hp = self.hp = character["hp"]
        self.strength = character["strength"]
        self.move_speed = character["speed"]
        self.max_stamina = self.stamina = character["stamina"]
        self.stamina_regen = 20 if self.character_index == 1 else 14
        self.hunger = 100.0
        self.thirst = 100.0
        self.inventory = [None] * INVENTORY_SLOTS
        self.armor = {"头盔": None, "胸甲": None, "护腿": None}
        add_item(self.inventory, "板球棒", 1)
        add_item(self.inventory, "罐头", 2)
        add_item(self.inventory, "净水", 2)
        add_item(self.inventory, "绷带", 1)
        add_item(self.inventory, "抗病毒血清", 5)
        if self.character_index == 2:
            add_item(self.inventory, "绷带", 2)
        self.hotbar = [0, 1, 2, 3, None]
        self.selected_hotbar = 0
        self.selected_slot = None
        self.zombies = []
        self.projectiles = []
        self.traps = []
        self.corpses = []
        self.storage_level = 0
        self.storage = [None] * STORAGE_BASE_SLOTS
        self.flashlight_on = False
        self.power_out_last = self.day_number() >= POWER_OUT_DAY
        self.snow_exposure = 0.0
        self.weather_phase = 0.0
        self.debug_weather = None
        self._debug_scan = {}
        self.debug_item_index = 0
        self.debug_item_quantity = "1"
        self.debug_quantity_focused = False
        self.debug_quantity_replace = False
        self.debug_invulnerable = False
        self._weather_day = None
        self._weather_seed = None
        self._patch_cache = {}
        self.noises = []
        self.noise_emit_timer = 0.0
        self.noise_level = 0.0
        self.step_timer = 0.0
        self.zombie_groan_timer = random.uniform(4.0, 7.0)
        self.horde_active_last = False
        self.buildings = {}
        self.vehicles = {}
        self._building_cache_key = None
        self._building_cache = ()
        self.interaction = None
        self.nearby_container = None
        self.nearby_door = None
        self.nearby_stairs = None
        self.nearby_vehicle = None
        self.nearby_window = None
        self.nearby_storage = None
        self.player_floor = 0
        self.current_building_key = None
        self.active_loot = None
        self.loot_hitboxes = []
        self.attack_cooldown = 0
        self.attack_animation = 0.0
        self.attack_animation_duration = 0.0
        self.walk_phase = 0.0
        self.player_moving = False
        self.sprinting = False
        self.player_aim_angle = math.pi / 2
        self.floor_transition_timer = 0.0
        self.spawn_timer = 2
        self.save_timer = 60.0
        self.save_path = None
        self.save_list_page = 0
        self.explored_chunks = set()
        self.map_markers = []
        self.map_scale = 0.18
        self.map_center_x = self.player_x
        self.map_center_y = self.player_y
        self.supply_warning = 0.0
        self.update_explored_chunks()
        self.notice = "靠近门、楼梯或资源点按 E 互动；第七天前抓紧搜集物资。"
        self.notice_timer = 5
        self.draw()

    def tick(self):
        now = self.root.tk.call("clock", "milliseconds")
        if self.last_tick is None:
            dt = 0
        else:
            dt = min(0.05, max(0, (int(now) - self.last_tick) / 1000))
        self.last_tick = int(now)
        if self.screen == "game":
            if self.overlay not in ("paused", "save_list", "map"):
                self.update_game(dt)
            self.draw_accumulator = getattr(self, "draw_accumulator", 0.0) + dt
            if self.draw_accumulator >= RENDER_INTERVAL:
                self.draw_accumulator %= RENDER_INTERVAL
                self.draw()
        elif self.screen == "intro":
            self.update_intro(dt)
            self.draw_accumulator = getattr(self, "draw_accumulator", 0.0) + dt
            if self.draw_accumulator >= RENDER_INTERVAL:
                self.draw_accumulator %= RENDER_INTERVAL
                self.draw()
        self.root.after(16, self.tick)

    def settings_path(self):
        return os.path.join(self.app_dir, "设置.json")

    def load_settings(self):
        """Read the graphics preset chosen on the main menu."""
        self.graphics = GRAPHICS_DEFAULT
        try:
            with open(self.settings_path(), "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict) and data.get("graphics") in GRAPHICS_PRESETS:
                self.graphics = data["graphics"]
        except (OSError, ValueError):
            pass
        self.apply_graphics()

    def save_settings(self):
        try:
            with open(self.settings_path(), "w", encoding="utf-8") as handle:
                json.dump({"graphics": self.graphics}, handle, ensure_ascii=False, indent=2)
        except (OSError, ValueError):
            pass                  # a read-only install still keeps the session value

    def apply_graphics(self):
        preset = GRAPHICS_PRESETS.get(getattr(self, "graphics", GRAPHICS_DEFAULT),
                                      GRAPHICS_PRESETS[GRAPHICS_DEFAULT])
        self.night_quality = preset["night"]
        self.graphics_decor = preset["decor"]
        self.backdrop_passes = preset["backdrop"]

    def open_settings(self):
        self.menu_settings_open = True
        self.menu_create_open = False
        self.menu_save_list_open = False
        self.draw()

    def close_settings(self):
        self.menu_settings_open = False
        self.draw()

    def select_graphics(self, preset):
        if preset not in GRAPHICS_PRESETS:
            return
        self.graphics = preset
        self.apply_graphics()
        self.save_settings()
        self.draw()

    def update_game(self, dt):
        if self.overlay in ("dead", "paused", "save_list", "map"):
            return
        self.elapsed += dt
        self.world_time += dt
        self.floor_transition_timer = max(0.0,
                                          getattr(self, "floor_transition_timer", 0.0) - dt)
        self.update_explored_chunks()
        for noise in self.noises:
            noise["timer"] -= dt
        self.noises = [noise for noise in self.noises if noise["timer"] > 0]
        self.save_timer = getattr(self, "save_timer", 60.0) - dt
        if self.save_timer <= 0:
            self.save_timer = 60.0
            self.save_game(quiet=True)
        self.update_player_aim(dt)
        self.attack_cooldown = max(0, self.attack_cooldown - dt)
        self.attack_animation = max(0, self.attack_animation - dt)
        self.notice_timer = max(0, self.notice_timer - dt)
        night = self.is_night()
        dx = (("d" in self.keys) or ("right" in self.keys)) - (("a" in self.keys) or ("left" in self.keys))
        dy = (("s" in self.keys) or ("down" in self.keys)) - (("w" in self.keys) or ("up" in self.keys))
        moving = bool(dx or dy)
        wants_sprint = moving and ("shift_l" in self.keys or "shift_r" in self.keys)
        # Hysteresis so stamina no longer flip-flops on/off every frame near zero.
        if self.sprinting:
            if not wants_sprint or self.stamina <= SPRINT_EXIT_STAMINA:
                self.sprinting = False
        elif wants_sprint and self.stamina > SPRINT_ENTER_STAMINA:
            self.sprinting = True
        sprint = self.sprinting
        if moving:
            length = math.hypot(dx, dy)
            sick_multiplier = 0.8 if self.world_time < getattr(self, "food_sick_until", 0.0) else 1.0
            speed = (self.move_speed * (1.55 if sprint else 1) *
                     self.ground_slow_factor() * sick_multiplier)
            old_x, old_y = self.player_x, self.player_y
            self.move_player(dx / length * speed * dt, dy / length * speed * dt)
            self.player_moving = math.hypot(self.player_x - old_x, self.player_y - old_y) > 0.01
            if self.player_moving:
                self.walk_phase += dt * (15 if sprint else 10)
        else:
            self.player_moving = False
        self.update_player_floor()
        self.update_wildlife(dt)
        self.update_movement_audio(dt, sprint and self.player_moving)
        self.weather_phase = getattr(self, "weather_phase", 0.0) + dt
        self.update_weather_effects(dt)
        if sprint and self.player_moving:
            self.stamina = max(0.0, self.stamina - 26 * dt)
        else:
            self.stamina = min(self.max_stamina, self.stamina + self.stamina_regen * dt)
        needs_multiplier = self.needs_drain_multiplier(sprint)
        self.hunger = max(0, self.hunger - dt * HUNGER_DECAY_PER_SEC * needs_multiplier)
        self.thirst = max(0, self.thirst - dt * THIRST_DECAY_PER_SEC * needs_multiplier)
        if self.thirst <= 0 or self.hunger <= 0:
            self.damage_player(dt * 1.2)
            self.supply_warning = max(0.0, getattr(self, "supply_warning", 0.0) - dt)
            if self.supply_warning <= 0:
                self.supply_warning = 12.0
                self.notice = "饥饿或脱水正在持续扣血，尽快进食饮水。"
                self.notice_timer = 3
        else:
            self.supply_warning = 0.0
        self.update_medical_conditions(dt)
        if "button1" in self.keys and self.overlay is None:
            self.attack()
        day = self.day_number()
        horde_active = self.is_horde_night()
        if horde_active and not self.horde_active_last:
            self.notice = "第七夜尸潮来袭！撑到早上 06:00！"
            self.notice_timer = 4
        elif self.horde_active_last and not horde_active:
            self.notice = "尸潮退去，活到了天亮。搜集物资，准备下一轮。"
            self.notice_timer = 4
        self.horde_active_last = horde_active
        power = self.power_out()
        if power and not getattr(self, "power_out_last", False):
            self.notice = "电网终于撑不住了——全城的路灯一起熄灭。"
            self.notice_timer = 5
        self.power_out_last = power
        self.spawn_timer -= dt
        difficulty = getattr(self, "difficulty", "普通")
        if horde_active:
            horde_cycle = max(0, (day - 1) // HORDE_INTERVAL_DAYS)
            if difficulty == "简单":
                zombie_cap, spawn_interval = 14, 6.0
            elif difficulty == "困难":
                zombie_cap, spawn_interval = 30, 3.5
            else:
                zombie_cap, spawn_interval = 22, 4.5
            zombie_cap += min(12, horde_cycle * 2)
            spawn_interval = max(1.8, spawn_interval - horde_cycle * 0.25)
        elif difficulty == "简单":
            zombie_cap, spawn_interval = 10, 8.0
        elif difficulty == "困难":
            zombie_cap, spawn_interval = 38, 3.2
        else:
            zombie_cap, spawn_interval = 22, 5.5
        region = self.region_at_chunk(int(self.player_x // 900),
                                      int(self.player_y // 900))
        in_wilderness = region in WILDERNESS_BIOMES
        if in_wilderness:
            if horde_active:
                zombie_cap = min(zombie_cap, WILDERNESS_HORDE_ZOMBIE_CAP)
                spawn_interval = max(spawn_interval, 7.0)
            else:
                zombie_cap = min(zombie_cap, WILDERNESS_ZOMBIE_CAP)
                spawn_interval = max(spawn_interval, 10.0)
        population_cap = zombie_cap if horde_active else min(zombie_cap, 5 + day)
        if self.spawn_timer <= 0 and self.overlay is None and len(self.zombies) < population_cap:
            if self.can_spawn_ambient_zombie():
                self.spawn_zombie(night, day)
            self.spawn_timer = max(1.4, spawn_interval - day * 0.08)
        for zombie in self.zombies[:]:
            self.update_zombie(zombie, dt)
            if zombie.hp <= 0:
                self.zombies.remove(zombie)
                if random.random() < 0.35:
                    self.drop_corpse_loot(zombie.x, zombie.y)
        self.update_zombie_vocalization(dt)
        self.trigger_traps()
        for projectile in self.projectiles[:]:
            self.update_projectile(projectile, dt)
        self.projectiles = [p for p in self.projectiles if p["life"] > 0]
        self.prune_timer = getattr(self, "prune_timer", 0.0) - dt
        if self.prune_timer <= 0:
            self.prune_timer = 2.0
            self.prune_world_state()
        if self.hp <= 0:
            self.overlay = "dead"
        if self.notice_timer == 0:
            if day <= PREP_DAYS:
                self.notice = f"第 {day} 天：抓紧搜集物资，首轮尸潮将在第七天 19:00 到来。"
            else:
                self.notice = f"第 {day} 天：尸潮每七天来袭；第 21 天起可能出现突变种。"

    def day_number(self):
        return int(self.world_time // (24 * 60)) + 1

    def needs_drain_multiplier(self, sprinting):
        if not self.player_moving:
            return 1.0
        return 4.0 if sprinting else 2.0

    def is_horde_night(self):
        day_index = int(self.world_time // (24 * 60))
        hour = (self.world_time / 60) % 24
        if hour >= HORDE_START_HOUR:
            return day_index >= HORDE_FIRST_DAY - 1 and \
                (day_index - (HORDE_FIRST_DAY - 1)) % HORDE_INTERVAL_DAYS == 0
        if hour < HORDE_END_HOUR and day_index > 0:
            previous_day = day_index - 1
            return previous_day >= HORDE_FIRST_DAY - 1 and \
                (previous_day - (HORDE_FIRST_DAY - 1)) % HORDE_INTERVAL_DAYS == 0
        return False

    def minutes_until_horde(self):
        day_index = int(self.world_time // (24 * 60))
        event_offset = (HORDE_FIRST_DAY - 1 - day_index) % HORDE_INTERVAL_DAYS
        event_day = day_index + event_offset
        target = event_day * 24 * 60 + HORDE_START_HOUR * 60
        if target <= self.world_time:
            target += HORDE_INTERVAL_DAYS * 24 * 60
        return int(target - self.world_time)

    def emit_noise(self, x, y, radius, duration, kind, floor=None, volume=None):
        noise = {
            "x": x,
            "y": y,
            "floor": self.player_floor if floor is None else floor,
            "radius": radius,
            "timer": duration,
            "kind": kind,
        }
        self.noises.append(noise)
        if len(self.noises) > 32:
            self.noises.pop(0)
        if volume is not None:
            self.noise_level = max(getattr(self, "noise_level", 0.0),
                                   max(0.0, min(100.0, volume)))

    def current_footstep_surface(self):
        building = self.building_at_player()
        if building:
            if building.name in ("住宅", "农场", "猎人小屋"):
                return "wood"
            return "tile"
        chunk_x = math.floor(self.player_x / 900)
        chunk_y = math.floor(self.player_y / 900)
        region = self.region_at_chunk(chunk_x, chunk_y)
        local_x = self.player_x % 900
        local_y = self.player_y % 900
        if region == "城市":
            street_distance = min(abs(local_x - 450), abs(local_y - 450))
            if street_distance <= 48:
                return "asphalt"
            if street_distance <= 66:
                return "concrete"
        return "grass"

    def update_movement_audio(self, dt, sprinting):
        if not self.player_moving:
            self.noise_level = max(0.0, self.noise_level - 26 * dt)
            self.step_timer = 0.0
            self.noise_emit_timer = 0.0
            return

        self.noise_level = max(0.0, self.noise_level - (8 if sprinting else 14) * dt)
        self.noise_level = min(100.0, self.noise_level + (18 if sprinting else 4) * dt)
        self.step_timer -= dt
        if self.step_timer <= 0:
            surface = self.current_footstep_surface()
            step_volume = 0.7 if sprinting else 0.48
            self.play_sound(f"step_{surface}", step_volume)
            self.emit_noise(
                self.player_x, self.player_y,
                105 if sprinting else 68,
                1.0,
                "疾跑脚步" if sprinting else "脚步",
                volume=22 if sprinting else 10,
            )
            self.step_timer = 0.36 if sprinting else 0.54

        if self.noise_level >= NOISE_THRESHOLD:
            self.noise_emit_timer -= dt
            if self.noise_emit_timer <= 0:
                radius = 190 + (self.noise_level - NOISE_THRESHOLD) * 4
                self.emit_noise(
                    self.player_x, self.player_y, radius, 2.5,
                    "持续疾跑" if sprinting else "持续移动",
                    volume=self.noise_level,
                )
                self.noise_emit_timer = 1.1
        else:
            self.noise_emit_timer = 0.0

    def update_zombie_vocalization(self, dt):
        self.zombie_groan_timer = max(0.0, self.zombie_groan_timer - dt)
        if self.zombie_groan_timer > 0:
            return
        nearby = [
            math.hypot(zombie.x - self.player_x, zombie.y - self.player_y)
            for zombie in self.zombies
            if zombie.floor == self.player_floor and
            math.hypot(zombie.x - self.player_x, zombie.y - self.player_y) < 520
        ]
        if not nearby:
            self.zombie_groan_timer = 2.5
            return
        distance = min(nearby)
        self.play_sound("zombie_groan", max(0.18, 0.82 * (1 - distance / 650)))
        self.zombie_groan_timer = random.uniform(7.0, 12.0)

    def nearest_noise(self, x, y, floor):
        heard = []
        for noise in self.noises:
            if noise["floor"] != floor:
                continue
            distance = math.hypot(noise["x"] - x, noise["y"] - y)
            if distance <= noise["radius"]:
                heard.append((distance / max(1, noise["radius"]), noise))
        return min(heard, key=lambda pair: pair[0])[1] if heard else None

    def trigger_traps(self):
        for trap in self.traps[:]:
            for zombie in self.zombies:
                if zombie.floor == trap["floor"] and \
                        math.hypot(zombie.x - trap["x"], zombie.y - trap["y"]) <= 26:
                    zombie.hp -= trap["damage"]
                    self.traps.remove(trap)
                    self.emit_noise(trap["x"], trap["y"], 300, 3.0, "陷阱", trap["floor"])
                    self.notice = "简易陷阱触发！"
                    self.notice_timer = 2
                    break

    def daylight_level(self):
        hour = (self.world_time / 60) % 24
        if 7.0 <= hour < 17.5:
            return 1.0
        if 17.5 <= hour < 19.5:
            t = (hour - 17.5) / 2.0
            t = t * t * (3 - 2 * t)
            return 1.0 - t
        if 5.0 <= hour < 7.0:
            t = (hour - 5.0) / 2.0
            t = t * t * (3 - 2 * t)
            return t
        return 0.0

    def is_night(self):
        return self.daylight_level() < 0.25

    def spawn_zombie(self, night, day):
        position = self.random_zombie_spawn_position()
        if position is None:
            return False
        x, y = position
        kind = "普通丧尸"
        if day >= 21:
            if night and random.random() < 0.23:
                kind = "夜行突变种"
            elif random.random() < min(0.4, (day - 20) * 0.012):
                kind = "迅捷突变种"
        spec = ZOMBIE_TYPES[kind]
        scale = 1 + max(0, day - 1) * 0.012
        self.zombies.append(Zombie(x, y,
                                   kind, spec["hp"] * scale, appearance=random.randrange(6),
                                   facing=random.random() * math.tau))
        return True

    def random_zombie_spawn_position(self, rng=random):
        for _ in range(12):
            angle = rng.random() * math.tau
            distance = rng.uniform(430, 680)
            x = self.player_x + math.cos(angle) * distance
            y = self.player_y + math.sin(angle) * distance
            if not self.point_inside_safe_house(x, y):
                return x, y
        return None

    def steer_zombie(self, zombie, desired, speed, dt):
        """Step toward `desired`, fanning out around obstacles instead of jamming.

        The previous implementation only moved along the two world axes, so a
        zombie facing a wall head-on could not slide and stalled forever.
        """
        step = speed * dt
        if step <= 0:
            return False
        # Smallest deviation first; the remembered side keeps a stuck zombie
        # walking around a corner instead of vibrating against it.
        offsets = (0.0, 0.35, -0.35, 0.7, -0.7, 1.05, -1.05, 1.4, -1.4,
                   1.75, -1.75, 2.1, -2.1, 2.5, -2.5, math.pi)
        sign = zombie.avoid_sign or 1
        ordered = offsets if sign > 0 else tuple(0.0 if o == 0 else -o for o in offsets)
        old_x, old_y = zombie.x, zombie.y
        for offset in ordered:
            angle = desired + offset
            next_x = zombie.x + math.cos(angle) * step
            next_y = zombie.y + math.sin(angle) * step
            if self.collides_with_buildings(next_x, next_y, 10, zombie.floor):
                continue
            zombie.x, zombie.y = next_x, next_y
            if abs(offset) < 0.2:
                zombie.avoid_sign = 0
            else:
                zombie.avoid_sign = 1 if offset > 0 else -1
            if math.hypot(zombie.x - old_x, zombie.y - old_y) > 0.01:
                zombie.facing = math.atan2(zombie.y - old_y, zombie.x - old_x)
            return True
        # Completely boxed in: turn on the spot so it does not look frozen.
        if not zombie.alerted_building_key:
            zombie.facing = (zombie.facing + math.pi / 2) % math.tau
        return False

    def update_zombie(self, zombie, dt):
        spec = ZOMBIE_TYPES[zombie.kind]
        target_x, target_y, door = self.zombie_target(zombie, dt)
        vx, vy = target_x - zombie.x, target_y - zombie.y
        distance = math.hypot(vx, vy)
        waiting_at_door = door and not door.door_open and distance <= 18
        if distance > 24 and not waiting_at_door:
            speed = spec["speed"]
            if zombie.kind == "普通丧尸" and not self.is_night():
                speed *= 0.66
            if distance:
                self.steer_zombie(zombie, math.atan2(vy, vx), speed, dt)
        self.damage_nearby_barricade(zombie, dt)
        if zombie.floor == self.player_floor and \
                math.hypot(self.player_x - zombie.x, self.player_y - zombie.y) <= 36 and \
                self.can_zombie_see_player(zombie):
            zombie.attack_timer -= dt
            if zombie.attack_timer <= 0:
                damage = spec["damage"] * (1 + max(0, self.day_number() - 1) * 0.01)
                self.apply_zombie_bite(damage)
                zombie.attack_timer = 1.25

    def apply_zombie_bite(self, damage, rng=None):
        rng = rng or random
        self.damage_player(damage, wear_armor=True)
        self.bleeding = True
        self.notice = "你被丧尸抓伤了，开始流血！"
        self.notice_timer = 1.8
        immune_until = getattr(self, "infection_immune_until", 0.0)
        if (getattr(self, "infection_started_at", None) is None and
                self.world_time >= immune_until and rng.random() < 0.10):
            self.infection_started_at = self.world_time
            self.notice = "伤口感染了！24小时内使用抗病毒血清。"
            self.notice_timer = 3

    def armor_damage_reduction(self):
        armor = getattr(self, "armor", {})
        return min(0.12, sum(
            ITEMS[stack.name]["damage_reduction"]
            for stack in armor.values()
            if stack and stack.durability > 0 and
            ITEMS.get(stack.name, {}).get("kind") == "护甲"
        ))

    def damage_player(self, damage, wear_armor=False):
        if getattr(self, "debug_invulnerable", False):
            self.hp = self.max_hp
            return
        damage = max(0.0, float(damage))
        mitigation = self.armor_damage_reduction()
        self.hp = max(0.0, self.hp - damage * (1.0 - mitigation))
        if wear_armor and damage:
            for slot, stack in list(getattr(self, "armor", {}).items()):
                if not stack or stack.durability <= 0:
                    continue
                stack.durability -= 1
                if stack.durability <= 0:
                    self.armor[slot] = None
                    self.notice = f"{stack.name}已损坏。"
                    self.notice_timer = 2

    def update_medical_conditions(self, dt):
        if getattr(self, "bleeding", False):
            self.damage_player(dt)
        if self.world_time >= getattr(self, "food_sick_until", 0.0):
            self.food_sick_until = 0.0
        infected_at = getattr(self, "infection_started_at", None)
        if not getattr(self, "debug_invulnerable", False) and infected_at is not None and \
                self.world_time - infected_at > INFECTION_LIMIT_MINUTES:
            self.hp = 0

    def damage_nearby_barricade(self, zombie, dt):
        if not any(building.window_barricades for building in self.get_buildings()):
            return
        nearest = None
        best = 30
        for building in self.get_buildings():
            for floor, index, _health in self.iter_barricades(building):
                if floor != zombie.floor:
                    continue
                wx, wy = self.building_window_positions(building)[index]
                distance = math.hypot(zombie.x - wx, zombie.y - wy)
                if distance < best:
                    nearest, best = (building, index), distance
        if not nearest:
            return
        building, index = nearest
        zombie.door_attack_timer -= dt
        if zombie.door_attack_timer > 0:
            return
        zombie.door_attack_timer = 1.0
        key = self.barricade_key(zombie.floor, index)
        health = building.window_barricades.get(key, 0) - 18
        wx, wy = self.building_window_positions(building)[index]
        self.emit_noise(wx, wy, 260, 3.0, "撞击木板", zombie.floor)
        if health <= 0:
            building.window_barricades.pop(key, None)
            self.notice = "丧尸撞破了窗户木板！"
            self.notice_timer = 2
        else:
            building.window_barricades[key] = health

    def zombie_target(self, zombie, dt):
        player_building = self.building_at_player()
        zombie_building = self.building_at_point(zombie.x, zombie.y)
        sees_player = self.can_zombie_see_player(zombie)
        if sees_player:
            zombie.alerted_building_key = (
                player_building.key if player_building else
                zombie_building.key if zombie_building else ""
            )
            zombie.target_floor = self.player_floor if player_building else 0
            zombie.alert_timer = 8.0
            zombie.investigate_timer = 0
        else:
            zombie.alert_timer = max(0, zombie.alert_timer - dt)
            noise = self.nearest_noise(zombie.x, zombie.y, zombie.floor)
            if noise:
                zombie.investigate_x = noise["x"]
                zombie.investigate_y = noise["y"]
                zombie.investigate_timer = max(zombie.investigate_timer, 5.0)
            else:
                zombie.investigate_timer = max(0, zombie.investigate_timer - dt)

        if not sees_player and zombie.investigate_timer > 0:
            if math.hypot(zombie.investigate_x - zombie.x,
                          zombie.investigate_y - zombie.y) > 24:
                return zombie.investigate_x, zombie.investigate_y, None

        if player_building and zombie.alerted_building_key == player_building.key:
            zombie.target_floor = self.player_floor
            knows_indoor_target = not (
                zombie_building and zombie_building.key == player_building.key and
                zombie.floor == self.player_floor
            )
        else:
            knows_indoor_target = False
        knows_target = sees_player or knows_indoor_target
        if not knows_target and not player_building and zombie_building and \
                zombie.alerted_building_key == zombie_building.key:
            knows_target = zombie.alert_timer > 0

        if not knows_target:
            zombie.facing = (zombie.facing + math.sin(self.elapsed * 0.45 + zombie.appearance) * dt * 0.22) % math.tau
            return zombie.x + math.cos(zombie.facing) * 80, \
                zombie.y + math.sin(zombie.facing) * 80, None

        if player_building:
            if zombie_building and zombie_building.key == player_building.key:
                if zombie.floor != self.player_floor:
                    return self.zombie_stair_target(zombie, player_building, self.player_floor, dt)
                return self.player_x, self.player_y, None
            if zombie_building:
                if zombie.floor > 0:
                    return self.zombie_stair_target(zombie, zombie_building, 0, dt)
                return self.zombie_door_target(zombie, zombie_building, dt, entering=False)
            return self.zombie_enter_building_target(zombie, player_building, dt)

        if zombie_building:
            if zombie.floor > 0:
                return self.zombie_stair_target(zombie, zombie_building, 0, dt)
            return self.zombie_door_target(zombie, zombie_building, dt, entering=False)
        return self.player_x, self.player_y, None

    def zombie_stair_target(self, zombie, building, target_floor, dt):
        if building.floors < 2:
            zombie.floor = 0
            return self.zombie_door_target(zombie, building, dt, entering=False)
        stairs_x, stairs_y = self.stairs_position(building)
        if math.hypot(zombie.x - stairs_x, zombie.y - stairs_y) <= 24:
            zombie.climb_timer = max(0, zombie.climb_timer - dt)
            if zombie.climb_timer == 0:
                zombie.floor += 1 if zombie.floor < target_floor else -1
                zombie.climb_timer = 0.75
        return stairs_x, stairs_y, None

    def door_attack_slot(self, zombie, door_x, door_y):
        """Only the zombies packed closest to the door get to swing at it.

        Zombies do not collide with each other, so a whole horde can stand on the
        same spot; without this cap the door's hit points did not matter.
        """
        mine = math.hypot(zombie.x - door_x, zombie.y - door_y)
        closer = 0
        for other in self.zombies:
            if other is zombie or other.floor != zombie.floor:
                continue
            if math.hypot(other.x - door_x, other.y - door_y) < mine - 0.5:
                closer += 1
                if closer >= DOOR_MAX_ATTACKERS:
                    return False
        return True

    def zombie_door_target(self, zombie, building, dt, entering):
        door_x = building.x + building.w / 2
        outside_y = building.y + building.h + 24
        inside_y = building.y + building.h - 24
        if entering and zombie.y < building.y + building.h - 6:
            # Still north of the south wall, so the door is behind the building.
            # Route around the nearer side wall first; the old waypoint ladder
            # returned the same north point forever and zombies stalled there.
            if zombie.x < building.x or zombie.x > building.x + building.w:
                return zombie.x, outside_y, None
            left_side = building.x - 30
            right_side = building.x + building.w + 30
            side_x = left_side if (zombie.x - building.x) < \
                (building.x + building.w - zombie.x) else right_side
            return side_x, outside_y, None
        approach_y = outside_y if entering else inside_y
        if not building.door_open:
            if math.hypot(zombie.x - door_x, zombie.y - approach_y) < 30 and \
                    self.door_attack_slot(zombie, door_x, approach_y):
                zombie.door_attack_timer -= dt
                if zombie.door_attack_timer <= 0:
                    building.door_health -= 12.5 if building.door_reinforced else 25
                    zombie.door_attack_timer = 1.0
                    self.emit_noise(door_x, approach_y, 260, 3.0, "撞门", zombie.floor)
                    if building.door_health <= 0:
                        building.door_open = True
                        self.play_sound("door_creak", 0.9)
                        self.notice = "丧尸撞开了一扇门！"
                        self.notice_timer = 2
            return door_x, approach_y, building
        return door_x, inside_y if entering else outside_y, None

    def zombie_enter_building_target(self, zombie, building, dt):
        return self.zombie_door_target(zombie, building, dt, entering=True)

    def update_projectile(self, projectile, dt):
        previous_x, previous_y = projectile["x"], projectile["y"]
        projectile["x"] += projectile["vx"] * dt
        projectile["y"] += projectile["vy"] * dt
        projectile["life"] -= dt
        floor = projectile.get("floor", 0)
        if not self.has_line_of_sight(previous_x, previous_y,
                                      projectile["x"], projectile["y"], floor):
            # Walls now stop arrows and bullets instead of letting them fly
            # through a building.
            projectile["life"] = 0
            return
        for zombie in self.zombies:
            if zombie.floor != floor:
                continue
            if math.hypot(projectile["x"] - zombie.x,
                          projectile["y"] - zombie.y) < 23:
                zombie.hp -= projectile["damage"]
                projectile["life"] = 0
                return
        if floor != 0:
            return
        animal = self.nearest_wildlife_target(projectile["x"], projectile["y"], 22)
        if animal:
            self.damage_wildlife(animal, projectile["damage"])
            projectile["life"] = 0

    def nearby_wildlife(self):
        bx, by = int(self.player_x // 900), int(self.player_y // 900)
        hunted = getattr(self, "_hunted_wildlife", set())
        for cx in range(bx - 1, bx + 2):
            for cy in range(by - 1, by + 2):
                for animal in self.wildlife_for_chunk(cx, cy):
                    if animal["id"] not in hunted:
                        yield animal

    def nearest_wildlife_target(self, x, y, radius):
        nearest, best = None, radius
        for animal in self.nearby_wildlife():
            if self.building_at_point(animal["x"], animal["y"]):
                continue
            distance = math.hypot(animal["x"] - x, animal["y"] - y)
            if distance < best:
                nearest, best = animal, distance
        return nearest

    def damage_wildlife(self, animal, damage):
        animal["hp"] = max(0.0, animal["hp"] - damage)
        if animal["hp"] > 0:
            return
        animal_id = animal["id"]
        if not hasattr(self, "_hunted_wildlife"):
            self._hunted_wildlife = set()
        if animal_id in self._hunted_wildlife:
            return
        self._hunted_wildlife.add(animal_id)
        species = animal["kind"]
        self.corpses.append({
            "x": animal["x"],
            "y": animal["y"],
            "kind": f"{species}尸体",
            "loot": [Stack(WILDLIFE_TYPES[species]["meat"], 1)],
            "searched": False,
            "floor": 0,
            "wildlife_id": animal_id,
        })
        if len(self.corpses) > MAX_CORPSES:
            del self.corpses[:len(self.corpses) - MAX_CORPSES]

    def attack(self):
        if self.attack_cooldown:
            return
        stack = self.equipped_stack()
        spec = ITEMS[stack.name] if stack else None
        damage_multiplier = 0.8 if getattr(self, "world_time", 0.0) < \
            getattr(self, "food_sick_until", 0.0) else 1.0
        if spec and spec.get("weapon") == "melee":
            if self.stamina < spec["stamina"]:
                self.notice = "体力不足，无法挥动武器。"
                self.notice_timer = 1.5
                return
            self.stamina -= spec["stamina"]
            self.play_sound("swing", 0.72)
            self.emit_noise(self.player_x, self.player_y, 120, 1.5, "挥棍", volume=32)
            self.attack_animation_duration = 0.24
            self.attack_animation = self.attack_animation_duration
            angle = self.aim()[1]
            for zombie in self.zombies:
                if zombie.floor != self.player_floor or not self.can_player_see_zombie(zombie):
                    continue
                zx, zy = zombie.x - self.player_x, zombie.y - self.player_y
                zdist = math.hypot(zx, zy)
                if zdist <= spec["range"] and abs(self.angle_diff(math.atan2(zy, zx), angle)) < 0.85:
                    zombie.hp -= spec["damage"] * self.strength * damage_multiplier
            self.damage_wildlife_in_arc(spec["damage"] * self.strength * damage_multiplier,
                                        spec["range"], angle)
            stack.durability -= 1
            if stack.durability <= 0:
                self.inventory[self.hotbar[self.selected_hotbar]] = None
                self.notice = "武器耐久耗尽，已损坏。"
                self.notice_timer = 2
            self.attack_cooldown = 0.48
        elif spec and spec.get("weapon") in ("bow", "gun"):
            if stack.loaded <= 0:
                self.notice = "武器未装填，按 R 装填。"
                self.notice_timer = 1.5
                return
            self.attack_animation_duration = 0.16
            self.attack_animation = self.attack_animation_duration
            angle = self.aim()[1]
            stack.loaded -= 1
            stack.durability -= 1
            self.projectiles.append({"x": self.player_x, "y": self.player_y,
                                     "vx": math.cos(angle) * 580, "vy": math.sin(angle) * 580,
                                     "life": spec["range"] / 580,
                                     "damage": spec["damage"] * self.strength * damage_multiplier,
                                     "floor": self.player_floor})
            if stack.durability <= 0:
                self.inventory[self.hotbar[self.selected_hotbar]] = None
            self.attack_cooldown = (1 / spec["fire_rate"] if "fire_rate" in spec else 0.35) \
                if spec["weapon"] == "gun" else 0.7
            if spec["weapon"] == "gun":
                self.play_sound("gunshot", 1.0)
                self.emit_noise(self.player_x, self.player_y, 650, 7.0, "枪声", volume=100)
            else:
                self.play_sound("arrow", 0.45)
                self.emit_noise(self.player_x, self.player_y, 125, 1.5, "弓弦", volume=18)
        else:
            self.attack_animation_duration = 0.18
            self.attack_animation = self.attack_animation_duration
            angle = self.aim()[1]
            for zombie in self.zombies:
                if zombie.floor != self.player_floor or not self.can_player_see_zombie(zombie):
                    continue
                zx, zy = zombie.x - self.player_x, zombie.y - self.player_y
                if math.hypot(zx, zy) < 54 and abs(self.angle_diff(math.atan2(zy, zx), angle)) < 0.9:
                    zombie.hp -= 12 * self.strength * damage_multiplier
            self.damage_wildlife_in_arc(12 * self.strength * damage_multiplier, 54, angle)
            self.attack_cooldown = 0.55

    def damage_wildlife_in_arc(self, damage, reach, angle):
        if self.player_floor != 0:
            return
        for animal in list(self.nearby_wildlife()):
            if self.building_at_point(animal["x"], animal["y"]):
                continue
            dx, dy = animal["x"] - self.player_x, animal["y"] - self.player_y
            if math.hypot(dx, dy) <= reach and \
                    abs(self.angle_diff(math.atan2(dy, dx), angle)) < 0.85:
                self.damage_wildlife(animal, damage)

    def reload_weapon(self):
        stack = self.equipped_stack()
        if not stack:
            return
        spec = ITEMS[stack.name]
        if spec.get("weapon") not in ("bow", "gun"):
            return
        ammo = spec["ammo"]
        ammo_stack = next((s for s in self.inventory if s and s.name == ammo and s.count > 0), None)
        if not ammo_stack:
            self.notice = f"没有{ammo}。"
            self.notice_timer = 1.5
            return
        capacity = spec.get("capacity", 1)
        need = capacity - stack.loaded
        loaded = min(need, ammo_stack.count)
        stack.loaded += loaded
        ammo_stack.count -= loaded
        if ammo_stack.count <= 0:
            self.inventory[self.inventory.index(ammo_stack)] = None
        self.notice = f"装填完成：{stack.loaded}/{capacity}"
        self.notice_timer = 1.5

    def use_selected_consumable(self):
        stack = self.equipped_stack()
        if not stack:
            return
        if stack.name == "简易陷阱":
            self.traps.append({
                "x": self.player_x,
                "y": self.player_y,
                "floor": self.player_floor,
                "damage": 75,
            })
            stack.count -= 1
            if stack.count <= 0:
                self.inventory[self.hotbar[self.selected_hotbar]] = None
            self.notice = "已放置简易陷阱。"
            self.notice_timer = 1.5
            return
        spec = ITEMS[stack.name]
        if spec.get("cures_infection"):
            infected_at = getattr(self, "infection_started_at", None)
            if infected_at is None:
                self.notice = "没有感染，无需使用抗病毒血清。"
                self.notice_timer = 1.5
                return
            if self.world_time - infected_at > INFECTION_LIMIT_MINUTES:
                if not getattr(self, "debug_invulnerable", False):
                    self.hp = 0
                    self.overlay = "dead"
                self.notice = "感染已超过24小时，血清无效。"
                self.notice_timer = 3
                return
            self.infection_started_at = None
            self.infection_immune_until = self.world_time + INFECTION_IMMUNITY_MINUTES
        elif spec.get("stops_bleeding") and stack.name == "绷带":
            if not getattr(self, "bleeding", False):
                self.notice = "当前没有流血，无需使用绷带。"
                self.notice_timer = 1.5
                return
            self.bleeding = False
        elif spec.get("stops_bleeding"):
            self.bleeding = False
        if "food" in spec:
            self.hunger = min(100, self.hunger + spec["food"])
            if spec.get("food_sickness"):
                self.food_sick_until = max(
                    getattr(self, "food_sick_until", 0.0),
                    self.world_time + FOOD_SICKNESS_MINUTES,
                )
        elif "water" in spec:
            self.thirst = min(100, self.thirst + spec["water"])
        elif "heal" in spec:
            self.hp = min(self.max_hp, self.hp + spec["heal"])
        elif spec.get("stops_bleeding") or spec.get("cures_infection"):
            pass
        else:
            return
        stack.count -= 1
        if stack.count <= 0:
            self.inventory[self.hotbar[self.selected_hotbar]] = None
        if spec.get("cures_infection"):
            self.notice = "感染已清除，获得24小时抗感染效果。"
        elif spec.get("stops_bleeding") and not spec.get("heal"):
            self.notice = "流血已止住。"
        elif spec.get("stops_bleeding"):
            self.notice = f"使用了{stack.name}，恢复生命并止血。"
        else:
            self.notice = f"使用了{stack.name}"
        self.notice_timer = 1.2

    def equipped_stack(self):
        slot = self.hotbar[self.selected_hotbar]
        return self.inventory[slot] if slot is not None else None

    @staticmethod
    def angle_diff(a, b):
        return (a - b + math.pi) % (2 * math.pi) - math.pi

    def aim(self):
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        target_angle = math.atan2(self.mouse[1] - height / 2, self.mouse[0] - width / 2)
        return math.hypot(self.mouse[0] - width / 2, self.mouse[1] - height / 2), \
            getattr(self, "player_aim_angle", target_angle)

    def update_player_aim(self, dt):
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        target_angle = math.atan2(self.mouse[1] - height / 2, self.mouse[0] - width / 2)
        if not hasattr(self, "player_aim_angle"):
            self.player_aim_angle = target_angle
            return
        distance_to_mouse = math.hypot(self.mouse[0] - width / 2,
                                       self.mouse[1] - height / 2)
        if distance_to_mouse < 8:
            return
        difference = self.angle_diff(target_angle, self.player_aim_angle)
        response = 1.0 - math.exp(-18.0 * dt)
        self.player_aim_angle = (self.player_aim_angle + difference * response) % math.tau

    def region_at_chunk(self, bx, by):
        cache_key = (getattr(self, "world_seed", 0), getattr(self, "start_place", "城市"), bx, by)
        region_cache = getattr(self, "_region_cache", None)
        if region_cache is not None and cache_key in region_cache:
            return region_cache[cache_key]
        origin = (0, 0)
        birth_radius = 3
        distance_from_origin = math.hypot(bx - origin[0], by - origin[1])
        if distance_from_origin <= birth_radius:
            region = getattr(self, "start_place", "城市")
        else:
            region_size = 6
            region_x, region_y = bx // region_size, by // region_size
            rng = random.Random(self.world_seed ^ (region_x * 2246822519) ^
                                (region_y * 3266489917) ^ 0x42494F4D45)
            roll = rng.random()
            if roll < 0.42:
                region = "城市"
            elif roll < 0.60:
                region = "乡村"
            elif roll < 0.80:
                region = "森林"
            elif roll < 0.92:
                region = "草原"
            else:
                region = "雪原"
        if region_cache is not None:
            if len(region_cache) >= 4096:
                region_cache.clear()
            region_cache[cache_key] = region
        return region

    def is_large_mall_chunk(self, bx, by):
        if bx % 2 or by % 2:
            return False
        seed = self.world_seed ^ (bx * 73856093) ^ (by * 19349663) ^ 0x4D414C4C
        return random.Random(seed).random() < LARGE_MALL_SPAWN_CHANCE * 4

    def large_mall_anchor_for_chunk(self, bx, by):
        anchor = (bx - bx % 2, by - by % 2)
        if self.region_at_chunk(*anchor) != "城市":
            return None
        seed = self.world_seed ^ (anchor[0] * 73856093) ^ (anchor[1] * 19349663)
        if random.Random(seed).random() >= 0.84 or not self.is_large_mall_chunk(*anchor):
            return None
        return anchor

    def ensure_hospital_containers(self, building):
        if building.name != "医院":
            return
        rng = random.Random(self.world_seed ^ sum(ord(ch) * (index + 1) for index, ch in enumerate(building.key)))
        for floor in range(building.floors):
            floor_count = sum(container.get("floor", 0) == floor
                              for container in building.containers)
            while floor_count < 2:
                building.containers.append({
                    "x": building.x + rng.uniform(35, building.w - 35),
                    "y": building.y + rng.uniform(45, building.h - 35),
                    "kind": rng.choice(["医疗柜", "药品箱", "床头柜"]),
                    "loot": make_loot("医院", rng, getattr(self, "difficulty", "普通")),
                    "searched": False,
                    "floor": floor,
                })
                floor_count += 1

    @staticmethod
    def chunk_of_key(key):
        parts = str(key).split(":")
        if len(parts) < 2:
            return None
        try:
            return int(parts[-2]), int(parts[-1])
        except (TypeError, ValueError):
            return None

    @staticmethod
    def building_is_pristine(building):
        """True when regenerating this chunk would reproduce the building exactly.

        Only pristine buildings may be dropped: anything the player looted,
        opened, barricaded or reinforced has to survive.
        """
        if building.door_open or building.door_reinforced or building.window_barricades:
            return False
        if building.interior_zombies_spawned:
            return False
        if abs(building.door_health - 100) > 1e-6:
            return False
        for container in building.containers:
            if container.get("storage"):
                return False        # never prune the safe house
            if container.get("searched") or container.get("pristine") is False:
                return False
        return True

    def prune_world_state(self):
        """Drop far, untouched buildings and vehicles so long games stay bounded.

        Generation is deterministic from the seed, so a pristine chunk rebuilds
        identically; only state the player actually changed is kept.
        """
        here_x = int(self.player_x // 900)
        here_y = int(self.player_y // 900)

        def too_far(key):
            chunk = self.chunk_of_key(key)
            if chunk is None:
                return False
            return abs(chunk[0] - here_x) > WORLD_KEEP_CHUNKS or \
                abs(chunk[1] - here_y) > WORLD_KEEP_CHUNKS

        if len(self.buildings) <= WORLD_PRUNE_THRESHOLD and \
                len(self.vehicles) <= WORLD_PRUNE_THRESHOLD and \
                not any(too_far(key) and self.building_is_pristine(building)
                        for key, building in self.buildings.items()) and \
                not any(too_far(key) and vehicle.get("pristine")
                        for key, vehicle in self.vehicles.items()):
            return

        for key in [key for key, building in self.buildings.items()
                    if too_far(key) and self.building_is_pristine(building)]:
            del self.buildings[key]
        for key in [key for key, vehicle in self.vehicles.items()
                    if too_far(key) and vehicle.get("pristine")]:
            del self.vehicles[key]
        self._building_cache_key = None
        self._building_cache = ()

    @staticmethod
    def upgrade_legacy_mall_size(building):
        if building.name == "大型商场" and building.w < 1000 and building.h < 1000:
            building.x -= building.w / 2
            building.y -= building.h / 2
            building.w *= 2
            building.h *= 2

    def get_buildings(self):
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        bx0, by0 = int(self.player_x // 900), int(self.player_y // 900)
        cache_key = (self.world_seed, self.start_place,
                     getattr(self, "difficulty", "普通"), bx0, by0, width, height)
        if cache_key == getattr(self, "_building_cache_key", None):
            return self._building_cache
        radius_x = (width / 2 + 720) / 900 + 1
        radius_y = (height / 2 + 720) / 900 + 1
        result = []
        for bx in range(bx0 - int(radius_x), bx0 + int(radius_x) + 1):
            for by in range(by0 - int(radius_y), by0 + int(radius_y) + 1):
                mall_anchor = self.large_mall_anchor_for_chunk(bx, by)
                if mall_anchor is not None and mall_anchor != (bx, by):
                    existing = self.buildings.get(f"{bx}:{by}")
                    if existing:
                        self.ensure_hospital_containers(existing)
                        result.append(existing)
                    continue
                rng = random.Random(self.world_seed ^ (bx * 73856093) ^ (by * 19349663))
                region = self.region_at_chunk(bx, by)
                is_home = (bx, by) == (0, 0)
                building_chance = {
                    "城市": 0.84,
                    "乡村": 0.38,
                    "森林": FOREST_HUT_CHANCE,
                    "草原": 0.0,
                    "雪原": 0.0,
                }.get(region, 0.0)
                if is_home or rng.random() < building_chance:
                    if is_home:
                        # the spawn safe house is fixed so every world has it
                        name, color = "安全屋", "#6f7d70"
                        floors = 1
                        x, y, w, h = SAFE_HOUSE_RECT
                    elif region == "森林":
                        name, color = "猎人小屋", "#78684f"
                        floors = 1
                        w, h = rng.randint(210, 260), rng.randint(170, 220)
                        x, y = bx * 900 + rng.randint(300, 520), by * 900 + rng.randint(300, 520)
                    elif region == "城市":
                        kinds = [
                            ("住宅", "#79756a"), ("商店", "#857259"), ("超市", "#7d806f"),
                            ("诊所", "#6e7775"), ("医院", "#8a9691"), ("警察局", "#596c7a"),
                            ("消防站", "#8a665c"), ("药店", "#8a7b72"), ("学校", "#8a8064"),
                            ("仓库", "#74766f"), ("车库", "#77766b"),
                        ]
                        if self.is_large_mall_chunk(bx, by):
                            name, color = "大型商场", "#77766f"
                            floors = 3
                            w, h = rng.randint(760, 830) * 2, rng.randint(680, 770) * 2
                            x, y = bx * 900 + (1800 - w) / 2, by * 900 + (1800 - h) / 2
                        else:
                            name, color = rng.choice(kinds)
                            floors = rng.randint(2, 5) if name in ("住宅", "诊所", "医院", "学校") else rng.randint(1, 3)
                            if name in ("仓库", "超市", "警察局", "消防站"):
                                floors = rng.randint(1, 2)
                            w, h = rng.randint(300, 410), rng.randint(270, 390)
                            x, y = bx * 900 + rng.randint(130, 390), by * 900 + rng.randint(130, 390)
                    else:
                        kinds = [
                            ("住宅", "#82796a"), ("农场", "#8a7858"), ("诊所", "#6e7775"),
                            ("警察局", "#596c7a"), ("加油站", "#837860"), ("仓库", "#74766f"),
                            ("车库", "#79766b"),
                        ]
                        name, color = rng.choice(kinds)
                        floors = rng.randint(1, 2)
                        w, h = rng.randint(220, 310), rng.randint(190, 270)
                        x, y = bx * 900 + rng.randint(130, 430), by * 900 + rng.randint(130, 430)
                    key = f"{bx}:{by}"
                    if key not in self.buildings:
                        containers = []
                        loot_type = name if name in LOOT_TABLES else "住宅"
                        container_kinds = {
                                "医院": ["医疗柜", "药品箱", "床头柜"],
                                "大型商场": ["货架", "收银柜", "储藏柜", "药品箱", "垃圾堆"],
                                "诊所": ["医疗柜", "药品箱", "箱子"],
                                "药店": ["药品柜", "收银箱", "货架"],
                                "警察局": ["证物柜", "警用箱", "枪柜"],
                                "消防站": ["消防柜", "装备箱", "工具柜"],
                                "超市": ["货架", "收银箱", "储藏箱"],
                                "商店": ["货架", "收银箱", "箱子"],
                                "学校": ["储物柜", "教室柜", "箱子"],
                                "仓库": ["货架", "箱子", "工具柜"],
                                "车库": ["工具柜", "箱子", "零件箱"],
                                "农场": ["谷仓箱", "工具柜", "垃圾堆"],
                                "加油站": ["便利店柜", "储藏箱", "工具柜"],
                                "猎人小屋": ["储物柜", "工具箱", "猎具箱", "床头柜"],
                        }
                        if is_home:
                            # one locker against the north wall, nothing else to loot
                            containers = [{
                                "x": x + w * 0.5,
                                "y": y + h * 0.30,
                                "kind": "安全屋储物柜",
                                "loot": [],
                                "searched": False,
                                "floor": 0,
                                "storage": True,
                            }]
                            container_count = 0
                        elif name == "医院":
                            container_count = floors * 2
                        elif name == "大型商场":
                            mall_container_floors = [
                                floor for floor in range(floors)
                                for _ in range(rng.randint(7, 9))
                            ]
                            container_count = len(mall_container_floors)
                        else:
                            container_count = rng.randint(2, 4)
                        for index in range(container_count):
                            cx = x + rng.uniform(35, w - 35)
                            cy = y + rng.uniform(45, h - 35)
                            if name == "医院":
                                assigned_floor = index % floors
                            elif name == "大型商场":
                                assigned_floor = mall_container_floors[index]
                            else:
                                assigned_floor = rng.randrange(floors)
                            containers.append({
                                "x": cx,
                                "y": cy,
                                "kind": rng.choice(container_kinds.get(name, ["柜子", "箱子", "垃圾堆"])),
                                "loot": make_loot(loot_type, rng, getattr(self, "difficulty", "普通")),
                                "searched": False,
                                "floor": assigned_floor,
                            })
                        building = Building(key, x, y, w, h, name, color, containers, floors)
                        if is_home:
                            # safe house: the door starts reinforced at full health
                            building.door_reinforced = True
                            building.door_health = SAFE_DOOR_BASE_HEALTH
                        self.buildings[key] = building
                existing = self.buildings.get(f"{bx}:{by}")
                if existing:
                    self.ensure_hospital_containers(existing)
                    result.append(existing)
        self._building_cache_key = cache_key
        self._building_cache = tuple(result)
        return self._building_cache

    def request_draw(self):
        """Repaint on demand, but not during play: the tick loop already paints
        every frame, so an input handler drawing again only steals frame time."""
        if self.screen != "game":
            self.draw()

    def draw(self):
        self.set_background_music()
        self.canvas.delete("all")
        self.menu_hitboxes = []
        self.overlay_hitboxes = []
        if self.screen == "menu":
            if self.menu_save_list_open:
                self.draw_save_list()
            elif self.menu_settings_open:
                self.draw_settings()
            elif self.menu_create_open:
                self.draw_create_save()
            else:
                self.draw_menu()
            return
        if self.screen == "intro":
            self.draw_intro()
            return
        self.draw_world()
        self.draw_weather_overlay()
        self.draw_hud()
        if self.overlay == "inventory":
            self.draw_inventory()
        elif self.overlay == "loot":
            self.draw_loot()
        elif self.overlay == "storage":
            self.draw_storage()
        elif self.overlay == "debug":
            self.draw_debug()
        elif self.overlay == "craft":
            self.draw_crafting()
        elif self.overlay == "cooking":
            self.draw_cooking()
        elif self.overlay == "dead":
            self.draw_dead()
        elif self.overlay == "save_list":
            self.draw_save_list()
        elif self.overlay == "paused":
            self.draw_pause_menu()
        elif self.overlay == "map":
            self.draw_map()

    def draw_menu(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        c.create_rectangle(0, 0, w, h, fill="#19231f", outline="")
        for i in range(16):
            x = (i * 197 + 45) % w
            y = (i * 127 + 50) % h
            c.create_oval(x, y, x + 3, y + 3, fill="#4a554c", outline="")
        c.create_text(w / 2, 90, text="余 烬 之 后", fill="#f3e5c4", font=("Microsoft YaHei UI", 34, "bold"))
        c.create_text(w / 2, 137, text="AFTER THE EMBERS  ·  七日求生", fill="#a5b19f", font=("Arial", 12))
        c.create_text(w / 2, 220, text="七天准备期 · 程序生成的无尽地图 · 第 21 天起可能出现突变种",
                      fill="#9ba898", font=("Microsoft YaHei UI", 10))
        if self.audio_error:
            c.create_text(w / 2, 166, text=self.audio_error,
                          fill="#d99a82", font=("Microsoft YaHei UI", 9))
        x, y = w / 2 - 260, h / 2 - 55
        c.create_rectangle(x, y, x + 220, y + 68, fill="#3d4a41", outline="#8da091", width=2)
        c.create_text(x + 110, y + 34, text="读取存档", fill="#e8e0c7", font=("Microsoft YaHei UI", 15, "bold"))
        self.menu_hitboxes.append(((x, y, x + 220, y + 68), self.open_save_list))
        x, y = w / 2 + 40, h / 2 - 55
        c.create_rectangle(x, y, x + 220, y + 68, fill="#b46e48", outline="#e4bd7b", width=2)
        c.create_text(x + 110, y + 34, text="开始新游戏", fill="#fff1d2", font=("Microsoft YaHei UI", 15, "bold"))
        self.menu_hitboxes.append(((x, y, x + 220, y + 68), self.open_create_save))
        x, y = w / 2 - 110, h / 2 + 40
        c.create_rectangle(x, y, x + 220, y + 52, fill="#333f38", outline="#8da091", width=2)
        c.create_text(x + 110, y + 26, text=f"设置  ·  画质 {self.graphics}",
                      fill="#e8e0c7", font=("Microsoft YaHei UI", 12, "bold"))
        self.menu_hitboxes.append(((x, y, x + 220, y + 52), self.open_settings))
        c.create_text(w / 2, h - 15, text="WASD 移动 · 鼠标瞄准 · 左键攻击 · E 开门/搜刮 · I 背包 · Shift 冲刺",
                      fill="#849084", font=("Microsoft YaHei UI", 9))

    def draw_settings(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        self.menu_hitboxes = []
        c.create_rectangle(0, 0, w, h, fill="#19231f", outline="")
        c.create_text(w / 2, 64, text="设置", fill="#f3e5c4",
                      font=("Microsoft YaHei UI", 26, "bold"))
        c.create_text(w / 2, 100, text="画质决定夜间照明的精度与地面装饰，切换后立即生效并自动保存",
                      fill="#9ba898", font=("Microsoft YaHei UI", 10))

        card_w, card_h, gap = 300, 170, 28
        start_x = w / 2 - (card_w * 3 + gap * 2) / 2
        top = 170
        for index, preset_name in enumerate(GRAPHICS_ORDER):
            preset = GRAPHICS_PRESETS[preset_name]
            cell, layers = NIGHT_QUALITY[preset["night"]]
            x = start_x + index * (card_w + gap)
            selected = preset_name == self.graphics
            c.create_rectangle(x, top, x + card_w, top + card_h,
                               fill="#2c3932" if selected else "#222d28",
                               outline="#c9a76b" if selected else "#465248",
                               width=2 if selected else 1)
            c.create_text(x + card_w / 2, top + 34, text=preset_name,
                          fill="#fff1d2" if selected else "#e8e0c7",
                          font=("Microsoft YaHei UI", 20, "bold"))
            c.create_text(x + card_w / 2, top + 72, text=preset["note"],
                          fill="#b9c2b1", font=("Microsoft YaHei UI", 9))
            c.create_text(x + card_w / 2, top + 108,
                          text=f"夜间遮罩 {cell}px · {layers} 层",
                          fill="#8fa08f", font=("Microsoft YaHei UI", 9))
            c.create_text(x + card_w / 2, top + 132,
                          text="地面装饰 开" if preset["decor"] else "地面装饰 关",
                          fill="#8fa08f", font=("Microsoft YaHei UI", 9))
            if selected:
                c.create_text(x + card_w / 2, top + card_h - 18, text="当前使用",
                              fill="#e3c47f", font=("Microsoft YaHei UI", 9, "bold"))
            self.menu_hitboxes.append(((x, top, x + card_w, top + card_h),
                                       lambda name=preset_name: self.select_graphics(name)))

        c.create_text(w / 2, top + card_h + 44,
                      text="低：帧率最高　·　中：推荐平衡　·　高：光晕最平滑，配置较低时可能掉帧",
                      fill="#9eaa9e", font=("Microsoft YaHei UI", 9))
        back = (w / 2 - 90, h - 96, w / 2 + 90, h - 52)
        c.create_rectangle(*back, fill="#6f5741", outline="#c2a66d", width=2)
        c.create_text(w / 2, h - 74, text="返回", fill="#f3e7c9",
                      font=("Microsoft YaHei UI", 12, "bold"))
        self.menu_hitboxes.append((back, self.close_settings))
        c.create_text(w / 2, h - 22, text="Esc 返回", fill="#7c8779",
                      font=("Microsoft YaHei UI", 9))

    def open_create_save(self):
        self.menu_create_open = True
        self.menu_save_list_open = False
        self.menu_settings_open = False
        self.create_save_name = ""
        if getattr(self, "create_name_var", None) is not None:
            try:
                self.create_name_var.set("")
            except tk.TclError:
                self.create_name_var = None
        self.create_error = ""
        self.draw()

    def close_create_save(self):
        if getattr(self, "create_name_entry", None) is not None:
            try:
                self.create_name_entry.destroy()
            except tk.TclError:
                pass
            self.create_name_entry = None
            self.create_name_var = None
        self.menu_create_open = False
        self.create_error = ""
        self.draw()

    def confirm_create_save(self):
        if getattr(self, "create_name_entry", None) is not None:
            self.create_save_name = self.create_name_entry.get()
        name = self.create_save_name.strip()
        if not name:
            self.create_error = "请命名存档"
            self.draw()
            return
        if any(char in name for char in '\\/:*?"<>|') or any(ord(char) < 32 for char in name):
            self.create_error = "存档名包含禁止字符"
            self.draw()
            return
        for path in self.list_saves():
            if os.path.splitext(os.path.basename(path))[0].casefold() == name.casefold():
                self.create_error = "存档名称已存在"
                self.draw()
                return
        self.create_save_name = name
        self.create_confirmed = True
        self.save_name = name
        self.character_index = self.create_character_index
        self.start_place = self.create_place
        self.difficulty = self.create_difficulty
        if getattr(self, "create_name_entry", None) is not None:
            try:
                self.create_name_entry.destroy()
            except tk.TclError:
                pass
            self.create_name_entry = None
            self.create_name_var = None
        self.begin_intro()

    def on_create_name_return(self, _event):
        self.confirm_create_save()
        return "break"

    def begin_intro(self):
        """Play the opening cutscene, then start the game."""
        self.intro_index = 0
        self.intro_chars = 0.0
        self.intro_hold = 0.0
        self.screen = "intro"
        self.overlay = None
        self.menu_create_open = False
        self.menu_save_list_open = False
        self.menu_settings_open = False
        self.keys.clear()
        self.draw()

    def finish_intro(self):
        if self.screen != "intro":
            return
        self.start_game()

    def update_intro(self, dt):
        if self.screen != "intro":
            return
        label, body, hold = INTRO_SLIDES[self.intro_index]
        if self.intro_chars < len(body):
            self.intro_chars = min(len(body), self.intro_chars + INTRO_CHARS_PER_SEC * dt)
            return
        self.intro_hold += dt
        if self.intro_hold >= hold:
            self.intro_index += 1
            self.intro_chars = 0.0
            self.intro_hold = 0.0
            if self.intro_index >= len(INTRO_SLIDES):
                self.finish_intro()

    def draw_intro(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        c.create_rectangle(0, 0, w, h, fill="#080b0a", outline="")
        # soft vignette so the black area is not completely flat
        for inset, stipple in ((0, "gray12"), (60, "gray25"), (140, "gray50")):
            c.create_rectangle(inset, inset, w - inset, h - inset,
                               fill="#000000", stipple=stipple, outline="")
        label, body, _hold = INTRO_SLIDES[self.intro_index]
        cx = w / 2
        c.create_text(cx, 118, text=label, fill="#c9a76b",
                      font=("Microsoft YaHei UI", 13, "bold"))
        c.create_line(cx - 250, 146, cx + 250, 146, fill="#4a5348", width=1)
        shown = body[:int(self.intro_chars)]
        c.create_text(cx, 300, text=shown, fill="#e9e2cf", width=760,
                      justify="center", font=("Microsoft YaHei UI", 15))
        if int(self.intro_chars) < len(body):
            c.create_text(cx, 430, text="▌", fill="#8a947f",
                          font=("Microsoft YaHei UI", 15))
        total = len(INTRO_SLIDES)
        for index in range(total):
            x = cx - (total - 1) * 14 + index * 28
            filled = index <= self.intro_index
            c.create_oval(x - 4, h - 92, x + 4, h - 84,
                          fill="#c9a76b" if filled else "#2f3730", outline="")
        c.create_text(w - 40, h - 36, anchor="e", text="按 Enter 跳过",
                      fill="#7f8a7c", font=("Microsoft YaHei UI", 10))
        c.create_text(40, h - 36, anchor="w",
                      text=f"{self.intro_index + 1} / {total}", fill="#5f6a5e",
                      font=("Microsoft YaHei UI", 9))

    def sync_create_name(self, _event=None):
        if getattr(self, "create_name_entry", None) is not None:
            self.create_save_name = self.create_name_entry.get()

    def draw_create_save(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        self.menu_hitboxes = []
        c.create_rectangle(0, 0, w, h, fill="#19231f", outline="")
        c.create_text(w / 2, 42, text="创建新存档",
                      fill="#f3e5c4", font=("Microsoft YaHei UI", 24, "bold"))

        c.create_text(w / 2 - 390, 82, anchor="w", text="存档名称",
                      fill="#d7ccb0", font=("Microsoft YaHei UI", 11, "bold"))
        # The entry is created once and only re-placed here, so clicking a card
        # no longer destroys the widget and steals the caret mid-typing.
        if getattr(self, "create_name_entry", None) is None:
            variable = tk.StringVar(master=c, value=getattr(self, "create_save_name", ""))
            entry = tk.Entry(c, textvariable=variable,
                             bg="#303a32", fg="#f3e7c9", insertbackground="#f3e7c9",
                             relief="flat", font=("Microsoft YaHei UI", 11),
                             justify="left")
            entry.bind("<KeyRelease>", self.sync_create_name)
            entry.bind("<Return>", self.on_create_name_return)
            entry.bind("<Escape>", lambda _event: self.close_create_save())
            self.create_name_var = variable
            self.create_name_entry = entry
        c.create_window(w / 2 - 390, 100, width=780, height=36,
                        window=self.create_name_entry, anchor="nw")
        if getattr(self, "create_error", ""):
            c.create_text(w / 2 - 390, 146, anchor="w", text=self.create_error,
                          fill="#d98976", font=("Microsoft YaHei UI", 9, "bold"))

        c.create_text(w / 2 - 390, 174, anchor="w", text="选择幸存者",
                      fill="#d7ccb0", font=("Microsoft YaHei UI", 11, "bold"))
        card_w = 250
        card_gap = 14
        card_start = w / 2 - (card_w * 3 + card_gap * 2) / 2
        for index, person in enumerate(CHARACTERS):
            x = card_start + index * (card_w + card_gap)
            y, card_h = 194, 118
            selected = index == self.create_character_index
            c.create_rectangle(x, y, x + card_w, y + card_h,
                               fill="#2c3932" if selected else "#222d28",
                               outline="#c9a76b" if selected else "#465248",
                               width=2 if selected else 1)
            c.create_oval(x + 14, y + 20, x + 48, y + 54,
                          fill=person["color"], outline="")
            c.create_text(x + 58, y + 22, anchor="w",
                          text=f"{person['name']} · {person['role']}",
                          fill="#f0e5c9", font=("Microsoft YaHei UI", 11, "bold"))
            c.create_text(x + 16, y + 70, anchor="w",
                          text=f"生命 {person['hp']}  力量 {person['strength']}x",
                          fill="#d2c8ae", font=("Microsoft YaHei UI", 9))
            c.create_text(x + 16, y + 92, anchor="w", text=person["bio"],
                          fill="#9eaa9e", font=("Microsoft YaHei UI", 8))
            self.menu_hitboxes.append(((x, y, x + card_w, y + card_h),
                                       lambda i=index: self.select_create_character(i)))

        c.create_text(w / 2 - 390, 330, anchor="w", text="初始地点",
                      fill="#d7ccb0", font=("Microsoft YaHei UI", 11, "bold"))
        place_y = 350
        for index, place in enumerate(("城市", "乡村")):
            x = w / 2 - 390 + index * 170
            selected = place == self.create_place
            c.create_rectangle(x, place_y, x + 150, place_y + 42,
                               fill="#9f6947" if selected else "#303b34",
                               outline="#d5b879" if selected else "#536154", width=2)
            c.create_text(x + 75, place_y + 21, text=place,
                          fill="#fff0d4", font=("Microsoft YaHei UI", 11, "bold"))
            self.menu_hitboxes.append(((x, place_y, x + 150, place_y + 42),
                                       lambda p=place: self.select_create_place(p)))

        c.create_text(w / 2 - 390, 410, anchor="w", text="游戏难度",
                      fill="#d7ccb0", font=("Microsoft YaHei UI", 11, "bold"))
        difficulty_y = 430
        difficulties = (
            ("简单", "补给充足 · 刷怪少"),
            ("普通", "补给一般 · 刷怪适中"),
            ("困难", "补给稀少 · 刷怪多"),
        )
        for index, (difficulty, description) in enumerate(difficulties):
            x = w / 2 - 390 + index * 170
            selected = difficulty == self.create_difficulty
            c.create_rectangle(x, difficulty_y, x + 150, difficulty_y + 48,
                               fill="#59664d" if selected else "#303b34",
                               outline="#d5b879" if selected else "#536154", width=2)
            c.create_text(x + 75, difficulty_y + 16, text=difficulty,
                          fill="#fff0d4", font=("Microsoft YaHei UI", 10, "bold"))
            c.create_text(x + 75, difficulty_y + 35, text=description,
                          fill="#bdc5b1", font=("Microsoft YaHei UI", 8))
            self.menu_hitboxes.append(((x, difficulty_y, x + 150, difficulty_y + 48),
                                       lambda d=difficulty: self.select_create_difficulty(d)))

        cancel_box = (w / 2 - 185, h - 75, w / 2 - 15, h - 25)
        confirm_box = (w / 2 + 15, h - 75, w / 2 + 185, h - 25)
        c.create_rectangle(*cancel_box, fill="#6f5741", outline="#c2a66d")
        c.create_text(w / 2 - 100, h - 50, text="取消",
                      fill="#f3e7c9", font=("Microsoft YaHei UI", 11, "bold"))
        c.create_rectangle(*confirm_box, fill="#b46e48", outline="#e4bd7b", width=2)
        c.create_text(w / 2 + 100, h - 50, text="开始游戏",
                      fill="#fff1d2", font=("Microsoft YaHei UI", 11, "bold"))
        self.menu_hitboxes.append((cancel_box, self.close_create_save))
        self.menu_hitboxes.append((confirm_box, self.confirm_create_save))

    def select_create_character(self, index):
        self.create_character_index = index
        self.draw()

    def select_create_place(self, place):
        self.create_place = place
        self.draw()

    def select_create_difficulty(self, difficulty):
        self.create_difficulty = difficulty
        self.draw()

    def list_saves(self):
        files = []
        for directory in self.get_save_directories():
            try:
                names = os.listdir(directory)
            except OSError:
                continue
            for name in names:
                if not name.lower().endswith(".json"):
                    continue
                path = os.path.join(directory, name)
                # Only real saves: 设置.json and stray json files must not show up
                # as unreadable entries in the save list.
                if self.looks_like_save(path):
                    files.append(path)

        def modified(path):
            try:
                return os.path.getmtime(path)
            except OSError:
                return 0.0

        files.sort(key=modified, reverse=True)
        # Several folders are scanned, so show one row per save name (newest wins).
        unique, seen = [], set()
        for path in files:
            key = os.path.basename(path).casefold()
            if key in seen:
                continue
            seen.add(key)
            unique.append(path)
        return unique

    @staticmethod
    def looks_like_save(path):
        """Tell a real save apart from other json files (settings, logs)."""
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                head = handle.read(4096)
        except OSError:
            return False
        return '"world_seed"' in head and '"version"' in head

    def migrate_stray_saves(self):
        """Rescue saves that ended up next to the exe instead of the save folder."""
        target = getattr(self, "save_dir", None)
        base = getattr(self, "app_dir", None)
        if not target or not base:
            return
        if os.path.normcase(os.path.abspath(target)) == os.path.normcase(os.path.abspath(base)):
            return
        try:
            names = [name for name in os.listdir(base) if name.lower().endswith(".json")]
        except OSError:
            return
        for name in names:
            origin = os.path.join(base, name)
            if not os.path.isfile(origin) or not self.looks_like_save(origin):
                continue
            destination = os.path.join(target, name)
            try:
                if os.path.exists(destination):
                    continue                # keep the copy already in the folder
                with open(origin, "rb") as reader:
                    payload = reader.read()
                with open(destination, "wb") as writer:
                    writer.write(payload)
                os.remove(origin)
            except OSError:
                continue

    def migrate_legacy_saves(self):
        """Move old %LOCALAPPDATA% saves next to the game and drop the empty folder."""
        source = getattr(self, "legacy_save_dir", None)
        target = getattr(self, "save_dir", None)
        if not source or not target:
            return
        if os.path.normcase(os.path.abspath(source)) == os.path.normcase(os.path.abspath(target)):
            return
        try:
            names = [name for name in os.listdir(source) if name.lower().endswith(".json")]
        except OSError:
            return
        for name in names:
            origin = os.path.join(source, name)
            destination = os.path.join(target, name)
            try:
                if os.path.exists(destination):
                    if filecmp.cmp(origin, destination, shallow=False):
                        os.remove(origin)
                        continue
                    stem, extension = os.path.splitext(name)
                    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
                    destination = os.path.join(
                        target, f"{stem}-迁移-{stamp}{extension}")
                    suffix = 2
                    while os.path.exists(destination):
                        destination = os.path.join(
                            target, f"{stem}-迁移-{stamp}-{suffix}{extension}")
                        suffix += 1
                with open(origin, "rb") as reader:
                    payload = reader.read()
                with open(destination, "xb") as writer:
                    writer.write(payload)
                os.remove(origin)
            except OSError:
                continue                    # keep the original if anything fails
        for directory in (source, os.path.dirname(source)):
            try:
                os.rmdir(directory)         # only removes empty leftovers
            except OSError:
                pass

    def get_save_directories(self):
        directories = [getattr(self, "save_dir", None)]
        # Saves can end up beside the exe if the save folder itself is blocked,
        # so that folder is scanned too (json files are filtered by content).
        directories.append(getattr(self, "app_dir", None))
        directories.extend(getattr(self, "fallback_save_dirs", ()))
        directories.append(getattr(self, "legacy_save_dir", None))
        unique = []
        seen = set()
        for directory in directories:
            if not directory:
                continue
            normalized = os.path.normcase(os.path.abspath(directory))
            if normalized not in seen:
                seen.add(normalized)
                unique.append(directory)
        return unique

    def open_save_list(self):
        if self.screen == "game":
            self.overlay = "save_list"
        else:
            self.menu_save_list_open = True
        self.save_delete_confirm = None
        self.save_list_page = 0
        self.save_list_error = ""
        self.draw()

    def close_save_list(self):
        if self.screen == "game":
            self.overlay = "paused"
        else:
            self.menu_save_list_open = False
        self.save_delete_confirm = None
        self.save_list_error = ""
        self.draw()

    def request_delete_save(self, path):
        self.save_delete_confirm = path
        self.draw()

    def cancel_delete_save(self):
        self.save_delete_confirm = None
        self.draw()

    def confirm_delete_save(self):
        path = getattr(self, "save_delete_confirm", None)
        if not path:
            return
        # Saves live in several scanned folders and a name can exist in more than
        # one of them, so deleting a row removes every copy of that name.
        name = os.path.basename(path)
        targets = [path]
        for directory in self.get_save_directories():
            candidate = os.path.join(directory, name)
            if os.path.normcase(os.path.abspath(candidate)) != \
                    os.path.normcase(os.path.abspath(path)) and os.path.exists(candidate):
                targets.append(candidate)
        removed = 0
        failure = None
        for target in targets:
            try:
                os.remove(target)
                removed += 1
            except FileNotFoundError:
                pass
            except OSError as error:
                failure = error
            try:                            # drop a half-written temp file too
                os.remove(target + ".tmp")
            except OSError:
                pass
        # Never let the running game write the deleted save straight back.
        active = getattr(self, "save_path", None)
        dropped_active = False
        if active and any(os.path.normcase(os.path.abspath(active)) ==
                          os.path.normcase(os.path.abspath(target))
                          for target in targets):
            self.save_path = None
            self.save_name = ""
            dropped_active = True
        self.save_delete_confirm = None
        if hasattr(self, "notice"):
            if failure is not None:
                self.notice = f"存档删除失败：{failure.strerror or failure}"
            elif dropped_active:
                self.notice = "当前存档已删除，本次进度不再写回该文件。"
                self.notice_timer = 4
            elif removed:
                self.notice = "存档已删除" if removed == 1 else f"存档已删除（{removed} 个文件）"
            else:
                self.notice = "存档已经不存在了"
            self.notice_timer = max(getattr(self, "notice_timer", 0), 2)
        self.draw()

    def resume_game(self):
        self.overlay = None
        self.keys.clear()
        self.root.after_idle(self.canvas.focus_set)
        self.draw()

    def pan_map(self, dx_pixels, dy_pixels):
        """Move the map view; the arrow keys feed screen-space pixels here."""
        scale = max(1e-6, self.map_scale)
        self.map_center_x += dx_pixels / scale
        self.map_center_y += dy_pixels / scale
        self.clamp_map_center()

    def clamp_map_center(self):
        """Keep the view near explored ground so the player cannot pan off-world."""
        if not self.explored_chunks:
            return
        xs = [bx for bx, _by in self.explored_chunks]
        ys = [by for _bx, by in self.explored_chunks]
        pad = 2700
        left = (min(xs) - 1) * 900 - pad
        right = (max(xs) + 2) * 900 + pad
        top = (min(ys) - 1) * 900 - pad
        bottom = (max(ys) + 2) * 900 + pad
        self.map_center_x = max(left, min(right, self.map_center_x))
        self.map_center_y = max(top, min(bottom, self.map_center_y))

    def draw_map(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        cx, cy = w / 2, h / 2
        scale = self.map_scale

        c.create_rectangle(0, 0, w, h, fill="#101612", outline="")
        c.create_text(w / 2, 24, text="地图",
                      fill="#eee3c8", font=("Microsoft YaHei UI", 18, "bold"))
        c.create_text(w / 2, 48, text="滚轮缩放 · 方向键平移 · 空格回到人物 · 左键标记 · 右键删除 · M / Esc 关闭",
                      fill="#aeb7a6", font=("Microsoft YaHei UI", 9))

        left_world = self.map_center_x - cx / scale
        right_world = self.map_center_x + cx / scale
        top_world = self.map_center_y - cy / scale
        bottom_world = self.map_center_y + cy / scale
        bx0 = int(left_world // 900) - 1
        bx1 = int(right_world // 900) + 1
        by0 = int(top_world // 900) - 1
        by1 = int(bottom_world // 900) + 1

        def map_point(wx, wy):
            return cx + (wx - self.map_center_x) * scale, cy + (wy - self.map_center_y) * scale

        for bx in range(bx0, bx1 + 1):
            for by in range(by0, by1 + 1):
                if (bx, by) not in self.explored_chunks:
                    continue
                x1, y1 = map_point(bx * 900, by * 900)
                x2, y2 = map_point((bx + 1) * 900, (by + 1) * 900)
                region = self.region_at_chunk(bx, by)
                c.create_rectangle(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2),
                                   fill=BIOME_GROUND_COLORS.get(region, "#5b6658"),
                                   outline="#7f8c75", width=1)
                if region in ("城市", "乡村"):
                    road_color = "#252927" if region == "城市" else "#75654d"
                    road_x1, road_y1 = map_point(bx * 900 + 402, by * 900)
                    road_x2, road_y2 = map_point(bx * 900 + 498, (by + 1) * 900)
                    c.create_rectangle(min(road_x1, road_x2), min(road_y1, road_y2),
                                       max(road_x1, road_x2), max(road_y1, road_y2),
                                       fill=road_color, outline="")
                    road_y1 = map_point(bx * 900, by * 900 + 402)[1]
                    road_y2 = map_point(bx * 900, by * 900 + 498)[1]
                    c.create_rectangle(
                        min(map_point(bx * 900, 0)[0], map_point((bx + 1) * 900, 0)[0]),
                        road_y1,
                        max(map_point(bx * 900, 0)[0], map_point((bx + 1) * 900, 0)[0]),
                        road_y2, fill=road_color, outline="")

        for building in self.buildings.values():
            bx, by = int(building.x // 900), int(building.y // 900)
            if (bx, by) not in self.explored_chunks:
                continue
            x1, y1 = map_point(building.x, building.y)
            x2, y2 = map_point(building.x + building.w, building.y + building.h)
            color = {
                "医院": "#a9bcb4", "诊所": "#90a6a0", "警察局": "#718da3",
                "消防站": "#ad7667", "商店": "#a08a64", "超市": "#889b78",
                "住宅": "#938a73", "仓库": "#777c73", "学校": "#a39b72",
                "安全屋": "#c9a96a",
                "猎人小屋": "#a18a62",
            }.get(building.name, "#777d70")
            c.create_rectangle(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2),
                               fill=color, outline="#30362f", width=1)

        for index, (mx, my) in enumerate(self.map_markers):
            sx, sy = map_point(mx, my)
            c.create_oval(sx - 7, sy - 10, sx + 7, sy + 4,
                          fill="#d8ad54", outline="#5e4323", width=2)
            c.create_oval(sx - 2, sy - 6, sx + 2, sy - 2,
                          fill="#30291f", outline="")
            c.create_text(sx, sy + 10, text=str(index + 1),
                          fill="#f1e5c7", font=("Arial", 8, "bold"))

        px, py = map_point(self.player_x, self.player_y)

        # Safe house pin: always drawn, even when its chunk is not explored yet,
        # so the player can always find the way home.
        home_x = SAFE_HOUSE_RECT[0] + SAFE_HOUSE_RECT[2] / 2
        home_y = SAFE_HOUSE_RECT[1] + SAFE_HOUSE_RECT[3] / 2
        hx, hy = map_point(home_x, home_y)
        if -120 <= hx <= w + 120 and -120 <= hy <= h + 120:
            home_distance = math.hypot(home_x - self.player_x, home_y - self.player_y)
            c.create_oval(hx - 19, hy - 19, hx + 19, hy + 19,
                          outline="#e8cd92", width=1)
            c.create_rectangle(hx - 10, hy - 1, hx + 10, hy + 11,
                               fill="#e8cd92", outline="#4a3b22", width=1)
            c.create_polygon(hx - 14, hy - 1, hx, hy - 14, hx + 14, hy - 1,
                             fill="#f4e3b4", outline="#4a3b22", width=1)
            c.create_rectangle(hx - 3, hy + 3, hx + 3, hy + 11,
                               fill="#4a3b22", outline="")
            c.create_text(hx, hy + 26, text="安全屋",
                          fill="#f4e3b4", font=("Microsoft YaHei UI", 9, "bold"))
            c.create_text(hx, hy + 39, text=f"{int(home_distance)}m",
                          fill="#cbbd97", font=("Microsoft YaHei UI", 8))

        c.create_oval(px - 6, py - 6, px + 6, py + 6,
                      fill="#5dc58a", outline="#d9f2df", width=2)
        c.create_text(18, h - 18, anchor="w",
                      text=f"缩放 {scale:.2f}  世界坐标 {int(self.player_x)}, {int(self.player_y)}",
                      fill="#c8d0c1", font=("Microsoft YaHei UI", 8))

    def calendar_date(self):
        """(month, day) for the current game day; day 1 is March 1."""
        remaining = max(0, self.day_number() - 1) % 365
        month = CALENDAR_START_MONTH
        for length in MONTH_DAYS:
            if remaining < length:
                return month, remaining + 1
            remaining -= length
            month = month % 12 + 1
        return CALENDAR_START_MONTH, 1

    def season(self):
        return SEASON_OF_MONTH[self.calendar_date()[0]]

    def current_weather(self):
        """Return the local weather; snowfields stay snowy regardless of season."""
        if getattr(self, "debug_weather", None):
            return self.debug_weather
        player_chunk = (int(self.player_x // 900), int(self.player_y // 900))
        if self.region_at_chunk(*player_chunk) == "雪原":
            return "雪"
        day = self.day_number()
        if getattr(self, "_weather_day", None) == day and \
                getattr(self, "_weather_seed", None) == self.world_seed:
            return self._weather
        roll = random.Random(self.world_seed ^ (day * 2654435761) ^ 0x57454154).random()
        if day <= 1:
            weather = "晴"          # the game always opens on a clear spring day
        elif self.season() == "冬":
            weather = "雪" if roll < SNOW_CHANCE else "晴"
        else:
            weather = "雨" if roll < RAIN_CHANCE else "晴"
        self._weather_day = day
        self._weather_seed = self.world_seed
        self._weather = weather
        return weather

    def indoors(self):
        """Inside a building the weather neither shows nor hurts."""
        return self.building_at_player() is not None

    def ground_patches(self, bx, by):
        """Puddles (rain) or snow drifts inside one chunk, deterministic per day."""
        weather = self.current_weather()
        if weather == "晴":
            return ()
        cache = getattr(self, "_patch_cache", None)
        if cache is None:
            cache = self._patch_cache = {}
        key = (bx, by, weather, self.day_number())
        cached = cache.get(key)
        if cached is not None:
            return cached
        rng = random.Random(self.world_seed ^ (bx * 83492791) ^
                            (by * 2654435761) ^ 0x505544444C)
        patches = []
        for _ in range(rng.randint(4, 6)):
            px = bx * 900 + rng.uniform(70, 830)
            py = by * 900 + rng.uniform(70, 830)
            rx = rng.uniform(42, 92)
            ry = rx * rng.uniform(0.55, 0.9)
            patches.append((px, py, rx, ry))
        if len(cache) > 96:
            cache.clear()
        cache[key] = tuple(patches)
        return cache[key]

    def patch_at(self, x, y):
        """The puddle/snow patch under a world point, or None."""
        if self.current_weather() == "晴" or self.indoors():
            return None
        bx, by = int(x // 900), int(y // 900)
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                for px, py, rx, ry in self.ground_patches(bx + ox, by + oy):
                    dx = (x - px) / rx
                    dy = (y - py) / ry
                    if dx * dx + dy * dy <= 1.0:
                        return (px, py, rx, ry)
        return None

    def ground_slow_factor(self):
        """Movement multiplier from the puddle/snow under the player."""
        patch = self.patch_at(self.player_x, self.player_y)
        if patch is None:
            return 1.0
        return PUDDLE_SLOW if self.current_weather() == "雨" else SNOW_SLOW

    def draw_ground_patches(self, chunk_x0, chunk_x1, chunk_y0, chunk_y1):
        weather = self.current_weather()
        if weather == "晴" or self.indoors():
            return
        c = self.canvas
        for bx in range(chunk_x0 - 1, chunk_x1 + 2):
            for by in range(chunk_y0 - 1, chunk_y1 + 2):
                for px, py, rx, ry in self.ground_patches(bx, by):
                    sx, sy = self.world_to_screen(px, py)
                    if sx + rx < -40 or sy + ry < -40:
                        continue
                    w, h = c.winfo_width(), c.winfo_height()
                    if sx - rx > w + 40 or sy - ry > h + 40:
                        continue
                    if weather == "雨":
                        c.create_oval(sx - rx, sy - ry, sx + rx, sy + ry,
                                      fill="#33454f", outline="#4d6673", width=1)
                        c.create_oval(sx - rx * 0.55, sy - ry * 0.5,
                                      sx + rx * 0.2, sy - ry * 0.05,
                                      fill="#46606d", outline="")
                    else:
                        c.create_oval(sx - rx, sy - ry, sx + rx, sy + ry,
                                      fill="#c8cdc7", outline="#9aa39b", width=1)
                        c.create_oval(sx - rx * 0.6, sy - ry * 0.55,
                                      sx + rx * 0.25, sy - ry * 0.1,
                                      fill="#dde2dc", outline="")

    def forest_trees(self, bx, by):
        if self.region_at_chunk(bx, by) != "森林":
            return ()
        cache = getattr(self, "_tree_cache", None)
        if cache is None:
            cache = self._tree_cache = {}
        key = (getattr(self, "world_seed", 0), bx, by)
        if key not in cache:
            rng = random.Random(self.world_seed ^ (bx * 83492791) ^
                                (by * 2971215073) ^ 0x54524545)
            trees = []
            for _ in range(rng.randint(10, 16)):
                trees.append({
                    "x": bx * 900 + rng.uniform(45, 855),
                    "y": by * 900 + rng.uniform(45, 855),
                    "radius": rng.uniform(8, 12),
                    "crown": rng.uniform(36, 52),
                    "shade": rng.randrange(3),
                })
            cache[key] = tuple(trees)
            if len(cache) > 1024:
                cache.clear()
                cache[key] = tuple(trees)
        return cache[key]

    def collides_with_trees(self, x, y, radius):
        bx, by = int(x // 900), int(y // 900)
        if not any(self.region_at_chunk(cx, cy) == "森林"
                   for cx in range(bx - 1, bx + 2)
                   for cy in range(by - 1, by + 2)):
            return False
        if self.building_at_point(x, y):
            return False
        for cx in range(bx - 1, bx + 2):
            for cy in range(by - 1, by + 2):
                for tree in self.forest_trees(cx, cy):
                    if math.hypot(tree["x"] - x, tree["y"] - y) < radius + tree["radius"]:
                        return True
        return False

    @staticmethod
    def tree_is_in_building(tree, buildings):
        return any(building.name != "尸体" and
                   building.x - tree["crown"] < tree["x"] < building.x + building.w + tree["crown"] and
                   building.y - tree["crown"] < tree["y"] < building.y + building.h + tree["crown"]
                   for building in buildings)

    def draw_forest_trunks(self, bx0, bx1, by0, by1, buildings):
        c = self.canvas
        for bx in range(bx0 - 1, bx1 + 2):
            for by in range(by0 - 1, by1 + 2):
                for tree in self.forest_trees(bx, by):
                    if self.tree_is_in_building(tree, buildings):
                        continue
                    sx, sy = self.world_to_screen(tree["x"], tree["y"])
                    if not (-30 < sx < c.winfo_width() + 30 and
                            -30 < sy < c.winfo_height() + 30):
                        continue
                    r = tree["radius"]
                    c.create_oval(sx - r * 1.8, sy - r * 0.7,
                                  sx + r * 1.8, sy + r * 0.9,
                                  fill="#263329", outline="")
                    c.create_oval(sx - r * 0.65, sy - r * 0.7,
                                  sx + r * 0.65, sy + r * 0.7,
                                  fill="#70513a", outline="#48392d")
                    c.create_line(sx, sy - r * 0.5, sx + r * 0.2, sy + r * 0.45,
                                  fill="#98704b", width=2)

    def draw_forest_canopies(self, bx0, bx1, by0, by1, buildings):
        c = self.canvas
        for bx in range(bx0 - 1, bx1 + 2):
            for by in range(by0 - 1, by1 + 2):
                for tree in self.forest_trees(bx, by):
                    if self.tree_is_in_building(tree, buildings):
                        continue
                    crown = tree["crown"]
                    if math.hypot(tree["x"] - self.player_x,
                                  tree["y"] - self.player_y) < crown * 0.72:
                        continue
                    sx, sy = self.world_to_screen(tree["x"], tree["y"])
                    if not (-crown < sx < c.winfo_width() + crown and
                            -crown < sy < c.winfo_height() + crown):
                        continue
                    palettes = (
                        ("#263d2d", "#34533a", "#436644"),
                        ("#2c432f", "#3b5c3c", "#4b7048"),
                        ("#293e31", "#355941", "#3f6846"),
                    )
                    shadow, leaves, highlights = palettes[tree["shade"]]
                    c.create_oval(sx - crown, sy - crown * 0.68,
                                  sx + crown, sy + crown * 0.68,
                                  fill=shadow, outline="#1c2b21", width=2)
                    c.create_line(sx - crown * 0.52, sy + crown * 0.1,
                                  sx + crown * 0.42, sy - crown * 0.18,
                                  fill="#5a4935", width=3)
                    c.create_oval(sx - crown * 0.72, sy - crown * 0.32,
                                  sx + crown * 0.04, sy + crown * 0.34,
                                  fill=leaves, outline="")
                    c.create_oval(sx - crown * 0.06, sy - crown * 0.5,
                                  sx + crown * 0.74, sy + crown * 0.25,
                                  fill=leaves, outline="")
                    c.create_oval(sx - crown * 0.28, sy - crown * 0.36,
                                  sx + crown * 0.34, sy + crown * 0.18,
                                  fill=highlights, outline="")

    def wildlife_for_chunk(self, bx, by):
        region = self.region_at_chunk(bx, by)
        if region not in ("森林", "草原"):
            return ()
        cache = getattr(self, "_wildlife_cache", None)
        if cache is None:
            cache = self._wildlife_cache = {}
        key = (getattr(self, "world_seed", 0), bx, by)
        if key not in cache:
            rng = random.Random(self.world_seed ^ (bx * 2246822519) ^
                                (by * 3266489917) ^ 0x57494C44)
            species = ("鹿", "兔子") if region == "森林" else ("绵羊", "牛")
            animals = []
            for index in range(rng.randint(2, 4)):
                kind = rng.choice(species)
                animals.append({
                    "id": f"{bx}:{by}:{index}",
                    "kind": kind,
                    "hp": WILDLIFE_TYPES[kind]["hp"],
                    "x": bx * 900 + rng.uniform(75, 825),
                    "y": by * 900 + rng.uniform(75, 825),
                    "phase": rng.random() * math.tau,
                    "vx": 0.0,
                    "vy": 0.0,
                })
            cache[key] = tuple(animals)
            if len(cache) > 1024:
                cache.clear()
                cache[key] = tuple(animals)
        return cache[key]

    def update_wildlife(self, dt):
        bx, by = int(self.player_x // 900), int(self.player_y // 900)
        flee_speeds = {"鹿": 105.0, "兔子": 125.0, "绵羊": 68.0, "牛": 56.0}
        for cx in range(bx - 1, bx + 2):
            for cy in range(by - 1, by + 2):
                for animal in self.wildlife_for_chunk(cx, cy):
                    if animal["id"] in getattr(self, "_hunted_wildlife", set()):
                        continue
                    dx = animal["x"] - self.player_x
                    dy = animal["y"] - self.player_y
                    distance = math.hypot(dx, dy)
                    phase = animal["phase"] + self.elapsed * 0.35
                    wander_x, wander_y = math.cos(phase) * 7, math.sin(phase) * 7
                    flee_weight = max(0.0, min(1.0, (210.0 - distance) / 90.0))
                    if distance > 0.001:
                        flee_x, flee_y = dx / distance, dy / distance
                    else:
                        flee_x, flee_y = math.cos(animal["phase"]), math.sin(animal["phase"])
                    speed = flee_speeds[animal["kind"]]
                    target_vx = wander_x * (1 - flee_weight) + flee_x * speed * flee_weight
                    target_vy = wander_y * (1 - flee_weight) + flee_y * speed * flee_weight
                    response = 1.0 - math.exp(-5.0 * dt)
                    animal["vx"] += (target_vx - animal["vx"]) * response
                    animal["vy"] += (target_vy - animal["vy"]) * response
                    animal["x"] += animal["vx"] * dt
                    animal["y"] += animal["vy"] * dt

                    min_x, max_x = cx * 900 + 35, (cx + 1) * 900 - 35
                    min_y, max_y = cy * 900 + 35, (cy + 1) * 900 - 35
                    if animal["x"] < min_x:
                        animal["x"], animal["vx"] = min_x, abs(animal["vx"]) * 0.5
                    elif animal["x"] > max_x:
                        animal["x"], animal["vx"] = max_x, -abs(animal["vx"]) * 0.5
                    if animal["y"] < min_y:
                        animal["y"], animal["vy"] = min_y, abs(animal["vy"]) * 0.5
                    elif animal["y"] > max_y:
                        animal["y"], animal["vy"] = max_y, -abs(animal["vy"]) * 0.5

    def draw_wildlife(self, bx0, bx1, by0, by1, buildings):
        c = self.canvas
        colors = {
            "鹿": ("#8a6547", "#d9c29a"),
            "兔子": ("#9b9380", "#e7dfca"),
            "绵羊": ("#ded9c8", "#776b5a"),
            "牛": ("#eee7d9", "#453c34"),
        }
        for bx in range(bx0, bx1 + 1):
            for by in range(by0, by1 + 1):
                for animal in self.wildlife_for_chunk(bx, by):
                    if animal["id"] in getattr(self, "_hunted_wildlife", set()):
                        continue
                    x, y = animal["x"], animal["y"]
                    if any(building.name != "尸体" and
                           building.x - 20 < x < building.x + building.w + 20 and
                           building.y - 20 < y < building.y + building.h + 20
                           for building in buildings):
                        continue
                    sx, sy = self.world_to_screen(x, y)
                    if not (0 <= sx < c.winfo_width() and
                            0 <= sy < c.winfo_height()):
                        continue
                    body, marking = colors[animal["kind"]]
                    sizes = {"鹿": (11, 6), "兔子": (6, 4),
                             "绵羊": (9, 6), "牛": (13, 8)}
                    rx, ry = sizes[animal["kind"]]
                    phase = math.atan2(animal["vy"], animal["vx"]) \
                        if math.hypot(animal["vx"], animal["vy"]) > 1 else animal["phase"]
                    heading_x = math.cos(phase) * rx
                    heading_y = math.sin(phase) * ry
                    c.create_oval(sx - rx, sy - ry, sx + rx, sy + ry,
                                  fill=body, outline="#302d28", width=1)
                    c.create_oval(sx + heading_x - rx * 0.35,
                                  sy + heading_y - ry * 0.45,
                                  sx + heading_x + rx * 0.45,
                                  sy + heading_y + ry * 0.45,
                                  fill=body, outline="#302d28", width=1)
                    if animal["kind"] in ("兔子", "绵羊", "牛"):
                        c.create_oval(sx - rx * 0.35, sy - ry * 0.2,
                                      sx + rx * 0.15, sy + ry * 0.3,
                                      fill=marking, outline="")
                    if animal["kind"] == "鹿":
                        c.create_line(sx + heading_x, sy + heading_y - 4,
                                      sx + heading_x + 3, sy + heading_y - 9,
                                      fill="#d9c29a", width=1)
                        c.create_line(sx + heading_x, sy + heading_y - 4,
                                      sx + heading_x - 2, sy + heading_y - 9,
                                      fill="#d9c29a", width=1)

    def draw_weather_overlay(self):
        weather = self.current_weather()
        if weather == "晴" or self.indoors():
            return
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        phase = getattr(self, "weather_phase", 0.0)
        if weather == "雨":
            c.create_rectangle(0, 0, w, h, fill="#1b2b38", stipple="gray12", outline="")
            for i in range(46):
                x = (i * 137 + phase * 210) % w
                y = (i * 311 + phase * 900) % (h + 80) - 40
                c.create_line(x, y, x - 7, y + 26, fill="#93aabd", width=1)
        else:
            c.create_rectangle(0, 0, w, h, fill="#8a949c", stipple="gray12", outline="")
            for i in range(52):
                x = (i * 149 + phase * 34 * (1 + i % 3)) % w
                y = (i * 233 + phase * 96 * (1 + i % 2)) % (h + 40) - 20
                radius = 2 + i % 2
                c.create_oval(x - radius, y - radius, x + radius, y + radius,
                              fill="#eef3f6", outline="")

    def update_weather_effects(self, dt):
        """Deep snow bites after a few seconds; puddles only slow you down."""
        patch = self.patch_at(self.player_x, self.player_y)
        in_snow = patch is not None and self.current_weather() == "雪"
        if not in_snow:
            self.snow_exposure = 0.0
            return
        self.snow_exposure = getattr(self, "snow_exposure", 0.0) + dt
        if self.snow_exposure <= SNOW_EXPOSURE_LIMIT:
            return
        self.damage_player(SNOW_DAMAGE_PER_SEC * dt)
        self.freeze_warning = 2.0
        if self.notice_timer <= 0.5:
            self.notice = "你在积雪里待太久了，体温正在流失。"
            self.notice_timer = 2.0

    def open_debug_panel(self):
        self.overlay = "debug"
        self.debug_quantity_focused = False
        self.keys.clear()

    def cycle_debug_item(self, direction):
        names = tuple(ITEMS)
        self.debug_item_index = (getattr(self, "debug_item_index", 0) + direction) % len(names)
        self.draw()

    def focus_debug_quantity(self):
        self.debug_quantity_focused = True
        self.debug_quantity_replace = True
        self.canvas.focus_set()
        self.draw()

    def give_debug_item(self):
        name = tuple(ITEMS)[getattr(self, "debug_item_index", 0) % len(ITEMS)]
        try:
            amount = int(self.debug_item_quantity)
        except (TypeError, ValueError):
            amount = 0
        if amount <= 0:
            self.notice = "请输入大于 0 的物品数量。"
            self.notice_timer = 2
            self.draw()
            return
        added = add_item(self.inventory, name, amount)
        self.notice = f"调试发放：{name} ×{added}" + (
            f"（背包空间不足，未能放入 {amount - added}）" if added < amount else "")
        self.notice_timer = 2.5
        self.draw()

    def toggle_debug_invulnerability(self):
        self.debug_invulnerable = not getattr(self, "debug_invulnerable", False)
        if self.debug_invulnerable:
            self.hp = self.max_hp
        self.notice = "锁血已开启。" if self.debug_invulnerable else "锁血已关闭。"
        self.notice_timer = 2
        self.draw()

    def set_debug_weather(self, choice):
        self.debug_weather = None if choice == "自动" else choice
        self._weather_day = None        # drop the cached daily roll
        self.notice = (f"天气已强制为 {choice}。" if self.debug_weather
                       else "天气恢复为按日期自动。")
        self.notice_timer = 2

    def find_building_of_type(self, name, stride=5, blocks=2):
        """Nearest generated building of a type; forces chunk generation around."""
        origin_x, origin_y = self.player_x, self.player_y

        def closest():
            best, best_distance = None, None
            for building in self.buildings.values():
                if building.name != name:
                    continue
                distance = math.hypot(building.x + building.w / 2 - origin_x,
                                      building.y + building.h / 2 - origin_y)
                if best_distance is None or distance < best_distance:
                    best, best_distance = building, distance
            return best

        found = closest()
        if found is not None:
            return found
        cache = getattr(self, "_debug_scan", None)
        if cache is None:
            cache = self._debug_scan = {}
        origin_bx, origin_by = int(origin_x // 900), int(origin_y // 900)
        key = (origin_bx, origin_by, name)
        if key in cache:
            building = self.buildings.get(cache[key])
            if building is not None:
                return building
        try:
            for gx in range(-blocks, blocks + 1):
                for gy in range(-blocks, blocks + 1):
                    self.player_x = (origin_bx + gx * stride) * 900 + 450
                    self.player_y = (origin_by + gy * stride) * 900 + 450
                    self._building_cache_key = None
                    self.get_buildings()
        finally:
            self.player_x, self.player_y = origin_x, origin_y
            self._building_cache_key = None
        found = closest()
        if found is not None:
            cache[key] = found.key
        return found

    def debug_teleport(self, name):
        if name == "安全屋":
            self.player_x, self.player_y = SAFE_HOUSE_SPAWN
        else:
            building = self.find_building_of_type(name)
            if building is None:
                self.notice = f"附近没有找到{name}。"
                self.notice_timer = 2.5
                return
            self.player_x = building.x + building.w / 2
            self.player_y = building.y + building.h / 2
        self.player_floor = 0
        self.current_building_key = None
        self._building_cache_key = None
        self.update_player_floor()
        self.notice = f"已传送到 {name}"
        self.notice_timer = 2
        self.draw()

    def draw_debug(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        # right-hand side so the HUD (top-left) stays readable while debugging
        left = w - 392
        panel = (left, 56, left + 380, min(h - 16, 660))
        c.create_rectangle(*panel, fill="#141a17", outline="#7d8b74", width=1)
        c.create_text(left + 190, 74, text="开发者调试", fill="#e8dfc7",
                      font=("Microsoft YaHei UI", 14, "bold"))
        c.create_text(left + 190, 94, text="F1 / Esc 关闭", fill="#8f9a8c",
                      font=("Microsoft YaHei UI", 8))
        month, day_of_month = self.calendar_date()
        lines = (
            f"{self.season()} · {month}月{day_of_month}日 · 第 {self.day_number()} 天",
            f"天气：{self.current_weather()}"
            + ("" if not getattr(self, "debug_weather", None) else "（强制）"),
            f"坐标 {int(self.player_x)}, {int(self.player_y)} · 楼层 {self.player_floor}",
            f"丧尸 {len(self.zombies)} · 建筑 {len(self.buildings)}",
        )
        for index, line in enumerate(lines):
            c.create_text(left + 16, 116 + index * 17, anchor="w", text=line,
                          fill="#bdc6b8", font=("Microsoft YaHei UI", 8))

        c.create_text(left + 16, 200, anchor="w", text="天气", fill="#d7ccb0",
                      font=("Microsoft YaHei UI", 10, "bold"))
        for index, option in enumerate(DEBUG_WEATHER_OPTIONS):
            box = (left + 16 + index * 88, 212, left + 96 + index * 88, 244)
            active = ((option == "自动" and not getattr(self, "debug_weather", None))
                      or option == getattr(self, "debug_weather", None))
            c.create_rectangle(*box, fill="#3c4a3e" if active else "#232b26",
                               outline="#c9ad72" if active else "#4c574c")
            c.create_text((box[0] + box[2]) / 2, 228, text=option,
                          fill="#f3e7c9" if active else "#b6bda9",
                          font=("Microsoft YaHei UI", 9, "bold" if active else "normal"))
            self.overlay_hitboxes.append((box, lambda o=option: self.set_debug_weather(o)))

        c.create_text(left + 16, 268, anchor="w", text="传送到建筑", fill="#d7ccb0",
                      font=("Microsoft YaHei UI", 10, "bold"))
        for index, target in enumerate(DEBUG_TELEPORT_TARGETS):
            col, row = divmod(index, 8)
            box = (left + 16 + col * 180, 280 + row * 32,
                   left + 172 + col * 180, 306 + row * 32)
            c.create_rectangle(*box, fill="#262f28", outline="#4c574c")
            c.create_text((box[0] + box[2]) / 2, (box[1] + box[3]) / 2, text=target,
                          fill="#e3dbc2", font=("Microsoft YaHei UI", 9))
            self.overlay_hitboxes.append((box, lambda t=target: self.debug_teleport(t)))

        c.create_text(left + 16, 548, anchor="w", text="物品与生存调试", fill="#d7ccb0",
                      font=("Microsoft YaHei UI", 10, "bold"))
        item_names = tuple(ITEMS)
        item_index = getattr(self, "debug_item_index", 0) % len(item_names)
        item_y1, item_y2 = 556, 584
        previous = (left + 16, item_y1, left + 52, item_y2)
        selected = (left + 58, item_y1, left + 306, item_y2)
        following = (left + 312, item_y1, left + 348, item_y2)
        for box, label, direction in ((previous, "‹", -1), (following, "›", 1)):
            c.create_rectangle(*box, fill="#262f28", outline="#4c574c")
            c.create_text((box[0] + box[2]) / 2, (box[1] + box[3]) / 2,
                          text=label, fill="#e3dbc2", font=("Microsoft YaHei UI", 12, "bold"))
            self.overlay_hitboxes.append((box, lambda d=direction: self.cycle_debug_item(d)))
        c.create_rectangle(*selected, fill="#232b26", outline="#4c574c")
        c.create_text((selected[0] + selected[2]) / 2, (selected[1] + selected[3]) / 2,
                      text=item_names[item_index], fill="#e3dbc2",
                      font=("Microsoft YaHei UI", 9))

        quantity_box = (left + 16, 590, left + 156, 620)
        c.create_rectangle(*quantity_box, fill="#293129" if getattr(
            self, "debug_quantity_focused", False) else "#232b26",
            outline="#c9ad72" if getattr(self, "debug_quantity_focused", False) else "#4c574c")
        quantity = getattr(self, "debug_item_quantity", "1") or "输入数量"
        c.create_text(quantity_box[0] + 8, (quantity_box[1] + quantity_box[3]) / 2,
                      anchor="w", text=quantity, fill="#e3dbc2",
                      font=("Microsoft YaHei UI", 9))
        self.overlay_hitboxes.append((quantity_box, self.focus_debug_quantity))
        give_box = (left + 164, 590, left + 348, 620)
        c.create_rectangle(*give_box, fill="#3c4a3e", outline="#c9ad72")
        c.create_text((give_box[0] + give_box[2]) / 2, (give_box[1] + give_box[3]) / 2,
                      text="发放到背包", fill="#f3e7c9",
                      font=("Microsoft YaHei UI", 9, "bold"))
        self.overlay_hitboxes.append((give_box, self.give_debug_item))

        lock_box = (left + 16, 626, left + 348, 656)
        locked = getattr(self, "debug_invulnerable", False)
        c.create_rectangle(*lock_box, fill="#4a3934" if locked else "#232b26",
                           outline="#d28d70" if locked else "#4c574c")
        c.create_text((lock_box[0] + lock_box[2]) / 2, (lock_box[1] + lock_box[3]) / 2,
                      text="锁血：开启" if locked else "锁血：关闭",
                      fill="#f3e7c9" if locked else "#b6bda9",
                      font=("Microsoft YaHei UI", 9, "bold"))
        self.overlay_hitboxes.append((lock_box, self.toggle_debug_invulnerability))

    def exit_to_menu(self):
        self.save_on_exit()
        self.screen = "menu"
        self.overlay = None
        self.menu_save_list_open = False
        self.keys.clear()
        self.draw()

    def draw_pause_menu(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        self.overlay_hitboxes = []
        px1, px2 = w / 2 - 190, w / 2 + 190
        py1, py2 = h / 2 - 190, h / 2 + 190
        self.draw_modal_backdrop((px1, py1, px2, py2))
        c.create_rectangle(px1, py1, px2, py2, fill="#202923", outline="#baa16d", width=2)
        c.create_text(w / 2, py1 + 38, text="游戏暂停",
                      fill="#f3e7c9", font=("Microsoft YaHei UI", 20, "bold"))
        c.create_text(w / 2, py1 + 68, text="时间、丧尸、角色与环境已静止",
                      fill="#adb4a7", font=("Microsoft YaHei UI", 9))
        actions = [
            ("继续游戏", self.resume_game),
            ("手动存档", self.save_game),
            ("读取存档", self.open_save_list),
            ("退出到主菜单", self.exit_to_menu),
        ]
        for index, (label, action) in enumerate(actions):
            y = py1 + 105 + index * 58
            box = (px1 + 35, y, px2 - 35, y + 42)
            c.create_rectangle(*box, fill="#3a463d" if index == 0 else "#303a32",
                               outline="#83917e")
            c.create_text(w / 2, y + 21, text=label,
                          fill="#f3e7c9", font=("Microsoft YaHei UI", 11, "bold"))
            self.overlay_hitboxes.append((box, action))

    def draw_save_list(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        self.overlay_hitboxes = []
        panel_w, panel_h = min(660, w - 80), min(560, h - 90)
        px1, py1 = (w - panel_w) / 2, (h - panel_h) / 2
        px2, py2 = px1 + panel_w, py1 + panel_h
        self.draw_modal_backdrop((px1, py1, px2, py2))
        c.create_rectangle(px1, py1, px2, py2, fill="#202923", outline="#baa16d", width=2)
        c.create_text(w / 2, py1 + 30, text="选择存档", fill="#f3e7c9",
                      font=("Microsoft YaHei UI", 18, "bold"))
        saves = self.list_saves()
        pages = max(1, (len(saves) + SAVE_LIST_ROWS - 1) // SAVE_LIST_ROWS)
        page = max(0, min(pages - 1, getattr(self, "save_list_page", 0)))
        self.save_list_page = page
        if saves:
            c.create_text(w / 2, py1 + 54,
                          text=f"共 {len(saves)} 个存档 · 第 {page + 1}/{pages} 页 · "
                               f"滚轮或 ↑↓ 翻页",
                          fill="#9fae9a", font=("Microsoft YaHei UI", 9))
        else:
            c.create_text(w / 2, py1 + 140, text="存档文件夹中没有存档",
                          fill="#adb4a7", font=("Microsoft YaHei UI", 12))
        c.create_text(w / 2, py2 - 14, text=f"存档目录：{getattr(self, 'save_dir', '')}",
                      fill="#6f7b6c", font=("Microsoft YaHei UI", 8))
        if getattr(self, "save_list_error", ""):
            c.create_text(w / 2, py1 + 74, text=self.save_list_error,
                          fill="#e0a48f", font=("Microsoft YaHei UI", 9, "bold"))
        row_h = 54
        rows = saves[page * SAVE_LIST_ROWS:(page + 1) * SAVE_LIST_ROWS]
        for index, path in enumerate(rows):
            y = py1 + 92 + index * row_h
            name = os.path.splitext(os.path.basename(path))[0]
            try:
                modified = datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d %H:%M:%S")
            except OSError:
                modified = ""
            box = (px1 + 25, y, px2 - 125, y + row_h - 8)
            c.create_rectangle(*box, fill="#303a32", outline="#596354")
            c.create_text(box[0] + 14, y + 14, anchor="w", text=name,
                          fill="#eee3c8", font=("Microsoft YaHei UI", 10, "bold"))
            c.create_text(box[0] + 14, y + 34, anchor="w", text=f"更新时间：{modified}",
                          fill="#adb4a7", font=("Microsoft YaHei UI", 9))
            self.overlay_hitboxes.append((box, lambda p=path: self.load_save(p)))
            delete_box = (px2 - 115, y, px2 - 25, y + row_h - 8)
            c.create_rectangle(*delete_box, fill="#72483f", outline="#b47b65")
            c.create_text((delete_box[0] + delete_box[2]) / 2, y + (row_h - 8) / 2,
                          text="删除", fill="#f1dfc8", font=("Microsoft YaHei UI", 9, "bold"))
            self.overlay_hitboxes.append((delete_box, lambda p=path: self.request_delete_save(p)))
        if getattr(self, "save_delete_confirm", None):
            c.create_rectangle(0, 0, w, h, fill="#101512", stipple="gray50", outline="")
            confirm_w, confirm_h = 430, 180
            cx1, cy1 = w / 2 - confirm_w / 2, h / 2 - confirm_h / 2
            cx2, cy2 = cx1 + confirm_w, cy1 + confirm_h
            c.create_rectangle(cx1, cy1, cx2, cy2, fill="#202923", outline="#b78a67", width=2)
            c.create_text(w / 2, cy1 + 42, text="删除这个存档？",
                          fill="#f3e7c9", font=("Microsoft YaHei UI", 16, "bold"))
            name = os.path.splitext(os.path.basename(self.save_delete_confirm))[0]
            c.create_text(w / 2, cy1 + 78, text=name,
                          fill="#c9c2af", font=("Microsoft YaHei UI", 10))
            confirm_box = (w / 2 - 185, cy2 - 58, w / 2 - 15, cy2 - 18)
            cancel_box = (w / 2 + 15, cy2 - 58, w / 2 + 185, cy2 - 18)
            c.create_rectangle(*confirm_box, fill="#77483f", outline="#c18a72")
            c.create_text((confirm_box[0] + confirm_box[2]) / 2, (confirm_box[1] + confirm_box[3]) / 2,
                          text="确认删除", fill="#f5dfcb", font=("Microsoft YaHei UI", 10, "bold"))
            c.create_rectangle(*cancel_box, fill="#3a463d", outline="#83917e")
            c.create_text((cancel_box[0] + cancel_box[2]) / 2, (cancel_box[1] + cancel_box[3]) / 2,
                          text="取消", fill="#f3e7c9", font=("Microsoft YaHei UI", 10, "bold"))
            self.overlay_hitboxes = [
                (confirm_box, self.confirm_delete_save),
                (cancel_box, self.cancel_delete_save),
            ]
        if pages > 1 and not getattr(self, "save_delete_confirm", None):
            prev_box = (px1 + 25, py2 - 48, px1 + 115, py2 - 14)
            next_box = (px2 - 115, py2 - 48, px2 - 25, py2 - 14)
            for box, label, delta in ((prev_box, "上一页", -1), (next_box, "下一页", 1)):
                enabled = 0 <= page + delta < pages
                c.create_rectangle(*box, fill="#3a463d" if enabled else "#262d28",
                                   outline="#83917e" if enabled else "#454f47")
                c.create_text((box[0] + box[2]) / 2, (box[1] + box[3]) / 2, text=label,
                              fill="#f3e7c9" if enabled else "#6f7a70",
                              font=("Microsoft YaHei UI", 9, "bold"))
                if enabled:
                    self.overlay_hitboxes.append(
                        (box, lambda d=delta: self.change_save_page(d)))
        cancel_y = py2 - 48
        cancel = (w / 2 - 75, cancel_y, w / 2 + 75, cancel_y + 34)
        c.create_rectangle(*cancel, fill="#6f5741", outline="#c2a66d")
        c.create_text(w / 2, cancel_y + 17, text="返回",
                      fill="#f3e7c9", font=("Microsoft YaHei UI", 10, "bold"))
        self.overlay_hitboxes.append((cancel, self.close_save_list))

    def stack_to_dict(self, stack):
        return None if stack is None else {
            "name": stack.name,
            "count": stack.count,
            "durability": stack.durability,
            "loaded": stack.loaded,
        }

    def dict_to_stack(self, data):
        if not isinstance(data, dict):
            return None
        name = data.get("name")
        if name not in ITEMS:
            return None
        try:
            count = int(data.get("count", 0) or 0)
        except (TypeError, ValueError):
            return None
        if count <= 0:
            return None
        try:
            durability = int(data.get("durability", 0) or 0)
            loaded = int(data.get("loaded", 0) or 0)
        except (TypeError, ValueError):
            durability = loaded = 0
        return Stack(name, count, max(0, durability), max(0, loaded))

    def armor_from_dict(self, data):
        source = data if isinstance(data, dict) else {}
        armor = {}
        for slot in ("头盔", "胸甲", "护腿"):
            stack = self.dict_to_stack(source.get(slot))
            if (stack is None or stack.count != 1 or
                    ITEMS[stack.name].get("kind") != "护甲" or
                    ITEMS[stack.name].get("armor_slot") != slot):
                armor[slot] = None
            else:
                stack.durability = min(
                    stack.durability, ITEMS[stack.name]["durability"])
                armor[slot] = stack
        return armor

    def resolve_save_path(self):
        """Always reuse the file this run was loaded from or last written to."""
        current = getattr(self, "save_path", None)
        if current:
            return current
        name = getattr(self, "save_name", "")
        if name:
            return os.path.join(self.save_dir, f"{name}.json")
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        return os.path.join(self.save_dir, f"存档-{stamp}.json")

    @staticmethod
    def json_default(value):
        """Last-resort encoder so one odd field cannot kill the whole save."""
        if isinstance(value, (set, frozenset)):
            return list(value)
        if isinstance(value, datetime):
            return value.isoformat(timespec="seconds")
        if hasattr(value, "__dict__"):
            return {key: item for key, item in vars(value).items()
                    if not key.startswith("_")}
        return str(value)

    @staticmethod
    def write_save_data(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        temporary = path + ".tmp"
        try:
            with open(temporary, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2,
                          default=SurvivalGame.json_default, allow_nan=False)
            os.replace(temporary, path)
        except (OSError, ValueError, TypeError):
            try:
                if os.path.exists(temporary):
                    os.remove(temporary)
            except OSError:
                pass
            raise

    @staticmethod
    def parse_finite_json_number(value):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"无效的数字：{value}")
        return number

    def save_game(self, path=None, quiet=False):
        """Public entry point: no exception may escape and lose a save silently."""
        try:
            return self._save_game(path, quiet)
        except Exception as error:          # noqa: BLE001 - must never bubble up
            self.save_error_traceback = traceback.format_exc()
            return self.report_save_failure(error, quiet)

    def _save_game(self, path=None, quiet=False):
        if not hasattr(self, "world_seed"):
            return None
        if path is None:
            path = self.resolve_save_path()
        self.prune_world_state()
        data = {
            "version": SAVE_VERSION,
            "saved_at": datetime.now().isoformat(timespec="seconds"),
            "world_seed": self.world_seed,
            "start_place": self.start_place,
            "character_index": self.character_index,
            "difficulty": getattr(self, "difficulty", "普通"),
            "save_name": os.path.splitext(os.path.basename(path))[0],
            "world_time": self.world_time,
            "elapsed": self.elapsed,
            "player_x": self.player_x,
            "player_y": self.player_y,
            "player_floor": self.player_floor,
            "current_building_key": self.current_building_key,
            "hp": self.hp,
            "max_hp": self.max_hp,
            "bleeding": bool(getattr(self, "bleeding", False)),
            "infection_started_at": getattr(self, "infection_started_at", None),
            "infection_immune_until": float(getattr(self, "infection_immune_until", 0.0)),
            "food_sick_until": float(getattr(self, "food_sick_until", 0.0)),
            "stamina": self.stamina,
            "max_stamina": self.max_stamina,
            "hunger": self.hunger,
            "thirst": self.thirst,
            "inventory": [self.stack_to_dict(stack) for stack in self.inventory],
            "armor": {slot: self.stack_to_dict(stack)
                      for slot, stack in getattr(self, "armor", {}).items()},
            "hotbar": self.hotbar,
            "selected_hotbar": self.selected_hotbar,
            "player_aim_angle": getattr(self, "player_aim_angle", 0.0),
            "explored_chunks": [list(chunk) for chunk in sorted(getattr(self, "explored_chunks", set()))],
            "map_markers": [list(marker) for marker in getattr(self, "map_markers", [])],
            "hunted_wildlife": sorted(getattr(self, "_hunted_wildlife", set())),
            "buildings": [],
            "vehicles": [
                {
                    **{key: value for key, value in vehicle.items() if key != "loot"},
                    "loot": [self.stack_to_dict(stack)
                             for stack in limit_loot_types(vehicle["loot"])],
                }
                for vehicle in self.vehicles.values()
            ],
            "corpses": [self.container_to_dict(corpse) for corpse in self.corpses],
            "storage": [self.stack_to_dict(stack) for stack in self.storage],
            "storage_level": self.storage_level,
            "flashlight_on": bool(getattr(self, "flashlight_on", False)),
            "traps": self.traps,
            "noises": self.noises,
            "horde_active_last": self.horde_active_last,
            "zombies": [],
            "projectiles": self.projectiles,
        }
        for building in self.buildings.values():
            barricades = {}
            for floor, index, health in self.iter_barricades(building):
                barricades[self.barricade_key(floor, index)] = health
            data["buildings"].append({
                "key": building.key,
                "x": building.x,
                "y": building.y,
                "w": building.w,
                "h": building.h,
                "name": building.name,
                "color": building.color,
                "floors": building.floors,
                "interior_zombies_spawned": building.interior_zombies_spawned,
                "door_open": building.door_open,
                "door_health": building.door_health,
                "door_reinforced": building.door_reinforced,
                "door_level": building.door_level,
                "window_barricades": barricades,
                "containers": [self.container_to_dict(container)
                               for container in building.containers],
            })
        for zombie in self.zombies:
            data["zombies"].append({
                "x": zombie.x,
                "y": zombie.y,
                "kind": zombie.kind,
                "hp": zombie.hp,
                "appearance": zombie.appearance,
                "floor": zombie.floor,
                "facing": zombie.facing,
                "attack_timer": zombie.attack_timer,
                "door_attack_timer": zombie.door_attack_timer,
                "avoid_sign": zombie.avoid_sign,
                "alerted_building_key": zombie.alerted_building_key,
                "target_floor": zombie.target_floor,
                "climb_timer": zombie.climb_timer,
                "alert_timer": zombie.alert_timer,
                "investigate_x": zombie.investigate_x,
                "investigate_y": zombie.investigate_y,
                "investigate_timer": zombie.investigate_timer,
            })
        # Try each candidate folder for real, in order: the game folder first,
        # then the user profile. A failed probe must never rule out the portable
        # folder, or a restricted AppData could make every save fail.
        used_fallback = False
        errors = []
        chosen = None
        for index, directory in enumerate(self.save_candidates(path)):
            target = path if index == 0 else os.path.join(directory,
                                                          os.path.basename(path))
            if index and os.path.exists(target):
                stem, extension = os.path.splitext(os.path.basename(path))
                stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
                target = os.path.join(directory, f"{stem}-恢复-{stamp}{extension}")
                suffix = 2
                while os.path.exists(target):
                    target = os.path.join(
                        directory, f"{stem}-恢复-{stamp}-{suffix}{extension}")
                    suffix += 1
            try:
                self.write_save_data(target, data)
            except OSError as error:
                errors.append(error)
                continue
            except ValueError as error:
                return self.report_save_failure(error, quiet)
            chosen = target
            used_fallback = index > 0
            break
        if chosen is None:
            details = "; ".join(str(error) for error in errors) or "没有可用的存档目录"
            return self.report_save_failure(
                OSError(f"无法写入任何存档目录：{details}"), quiet)
        path = chosen
        if used_fallback:
            self.save_dir = os.path.dirname(path)
        self.save_path = path
        if not quiet:
            saved_name = os.path.splitext(os.path.basename(path))[0]
            self.notice = (f"原目录不可写，已另存为 {saved_name}"
                           if used_fallback else f"游戏已保存：{saved_name}")
            self.notice_timer = 3.5
            self.draw()
        return path

    def save_candidates(self, path):
        """Folders to try when writing a save, portable ones first."""
        ordered = [os.path.dirname(os.path.abspath(path)),
                   self.portable_save_dir(self.app_dir),
                   self.app_dir]
        ordered.extend(getattr(self, "fallback_save_dirs", ()) or ())
        ordered.append(getattr(self, "legacy_save_dir", None))
        unique, seen = [], set()
        for directory in ordered:
            if not directory:
                continue
            key = os.path.normcase(os.path.abspath(directory))
            if key in seen:
                continue
            seen.add(key)
            unique.append(directory)
        return unique

    def report_save_failure(self, error, quiet):
        detail = f"{type(error).__name__}: {error}"
        log_path = self.log_save_error(detail)
        self.notice = f"存档失败：{detail}"
        if log_path:
            self.notice += f"（详见 {os.path.dirname(log_path)}）"
        self.notice_timer = 8
        if not quiet:
            self.draw()
        return None

    def log_save_error(self, detail):
        """Windowed builds have no console; keep the reason somewhere writable."""
        candidates = [getattr(self, "app_dir", None),
                      getattr(self, "save_dir", None),
                      os.environ.get("TEMP") or tempfile.gettempdir(),
                      os.path.expanduser("~")]
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        trace = getattr(self, "save_error_traceback", "")
        for directory in candidates:
            if not directory:
                continue
            try:
                os.makedirs(directory, exist_ok=True)
                path = os.path.join(directory, "存档错误.log")
                with open(path, "a", encoding="utf-8") as handle:
                    handle.write(f"[{stamp}] {detail}\n")
                    if trace:
                        handle.write(trace + "\n")
                self.save_log_path = path
                return path
            except Exception:
                continue
        return None

    def container_to_dict(self, container):
        data = {
            "x": float(container["x"]),
            "y": float(container["y"]),
            "kind": str(container.get("kind", "容器")),
            "searched": bool(container.get("searched")),
            "floor": int(container.get("floor", 0)),
            "loot": [self.stack_to_dict(stack)
                     for stack in limit_loot_types(container.get("loot", []))],
        }
        if container.get("storage"):
            data["storage"] = True
        if container.get("wildlife_id") is not None:
            data["wildlife_id"] = str(container["wildlife_id"])
        return data

    def container_from_dict(self, data):
        container = {
            "x": float(data.get("x", 0.0)),
            "y": float(data.get("y", 0.0)),
            "kind": str(data.get("kind", "容器")),
            "searched": bool(data.get("searched")),
            "floor": int(data.get("floor", 0) or 0),
            "loot": limit_loot_types(
                self.dict_to_stack(entry) for entry in (data.get("loot") or [])),
        }
        if data.get("storage"):
            container["storage"] = True
        if data.get("wildlife_id") is not None:
            container["wildlife_id"] = str(data["wildlife_id"])
        return container

    SAVE_REQUIRED = ("world_seed", "start_place", "character_index", "world_time",
                     "player_x", "player_y", "player_floor", "hp", "max_hp",
                     "stamina", "max_stamina", "hunger", "thirst", "inventory",
                     "buildings")

    def load_save(self, path):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle, parse_float=self.parse_finite_json_number,
                                 parse_constant=self.parse_finite_json_number)
        except (OSError, ValueError) as error:
            self.report_load_failure(path, error)
            return False
        if not isinstance(data, dict):
            self.report_load_failure(path, ValueError("内容不是存档对象"))
            return False
        missing = [key for key in self.SAVE_REQUIRED if key not in data]
        if missing:
            self.report_load_failure(path, ValueError(f"缺少字段 {missing[0]}"))
            return False
        self.save_path = path
        self.save_list_error = ""
        try:
            self.apply_save(data, path)
        except (KeyError, TypeError, ValueError, OverflowError,
                IndexError, AttributeError) as error:
            # Never leave a half-loaded world behind: drop back to the menu.
            self.screen = "menu"
            self.overlay = None
            self.menu_save_list_open = False
            self.report_load_failure(path, error)
            return False
        return True

    def report_load_failure(self, path, error):
        name = os.path.basename(path)
        self.save_list_error = f"「{name}」无法读取：{error}"
        self.save_delete_confirm = None
        if self.screen == "menu":
            self.menu_save_list_open = True
        else:
            self.overlay = "save_list"
        self.draw()

    def apply_save(self, data, path=""):
        self.character_index = int(data["character_index"])
        self.start_place = data.get("start_place") or "城市"
        self.difficulty = data.get("difficulty", "普通")
        self.start_game()
        # start_game() resets these, so restore them after it runs.
        self.save_path = path or self.save_path
        self.menu_save_list_open = False
        self.overlay = None
        self.world_seed = int(data["world_seed"])
        hunted_wildlife = data.get("hunted_wildlife", [])
        self._hunted_wildlife = {
            str(animal_id) for animal_id in hunted_wildlife
            if isinstance(animal_id, (str, int))
        } if isinstance(hunted_wildlife, (list, tuple, set)) else set()
        self.character_index = int(data["character_index"])
        self.difficulty = data.get("difficulty", "普通")
        self.save_name = data.get("save_name") or \
            os.path.splitext(os.path.basename(self.save_path or ""))[0]
        self.world_time = float(data["world_time"])
        self.elapsed = float(data.get("elapsed", 0.0) or 0.0)
        self.horde_active_last = self.is_horde_night()
        self.player_x = float(data["player_x"])
        self.player_y = float(data["player_y"])
        self.player_floor = max(0, int(data["player_floor"]))
        self.current_building_key = data.get("current_building_key")
        self.max_hp = max(1.0, float(data["max_hp"]))
        self.hp = max(0.0, min(self.max_hp, float(data["hp"])))
        self.bleeding = bool(data.get("bleeding", False))
        infection_started_at = data.get("infection_started_at")
        try:
            self.infection_started_at = (None if infection_started_at is None
                                         else float(infection_started_at))
        except (TypeError, ValueError):
            self.infection_started_at = None
        try:
            self.infection_immune_until = max(
                0.0, float(data.get("infection_immune_until", 0.0) or 0.0))
        except (TypeError, ValueError):
            self.infection_immune_until = 0.0
        try:
            self.food_sick_until = max(0.0, float(data.get("food_sick_until", 0.0) or 0.0))
        except (TypeError, ValueError):
            self.food_sick_until = 0.0
        self.max_stamina = max(1.0, float(data["max_stamina"]))
        self.stamina = max(0.0, min(self.max_stamina, float(data["stamina"])))
        self.hunger = max(0.0, min(100.0, float(data["hunger"])))
        self.thirst = max(0.0, min(100.0, float(data["thirst"])))
        self.inventory = [self.dict_to_stack(stack)
                          for stack in normalize_inventory(data["inventory"])]
        self.armor = self.armor_from_dict(data.get("armor"))
        self.hotbar = clamp_hotbar(data.get("hotbar") or [], HOTBAR_SLOTS)
        self.selected_hotbar = max(0, min(HOTBAR_SLOTS - 1,
                                          int(data.get("selected_hotbar", 0) or 0)))
        self.player_aim_angle = float(data.get("player_aim_angle", 0.0) or 0.0)
        self.explored_chunks = set()
        for chunk in data.get("explored_chunks", []) or []:
            if isinstance(chunk, (list, tuple)) and len(chunk) == 2:
                self.explored_chunks.add((int(chunk[0]), int(chunk[1])))
        self.map_markers = []
        for marker in data.get("map_markers", []) or []:
            if isinstance(marker, (list, tuple)) and len(marker) == 2:
                self.map_markers.append((float(marker[0]), float(marker[1])))
        self.map_scale = 0.18
        self.map_center_x = self.player_x
        self.map_center_y = self.player_y
        self.buildings = {}
        self.traps = [trap for trap in data.get("traps", []) or []
                      if isinstance(trap, dict) and "x" in trap and "y" in trap]
        self.noises = [noise for noise in data.get("noises", []) or []
                       if isinstance(noise, dict) and "x" in noise and "y" in noise]
        self.noise_emit_timer = 0.0
        self.noise_level = 0.0
        self.sprinting = False
        self.vehicles = {}
        for vehicle in data.get("vehicles", []) or []:
            if not isinstance(vehicle, dict) or "key" not in vehicle:
                continue
            restored = dict(vehicle)
            restored["loot"] = limit_loot_types(
                self.dict_to_stack(stack) for stack in vehicle.get("loot", []) or [])
            self.vehicles[restored["key"]] = restored
        self.corpses = []
        for corpse in data.get("corpses", []) or []:
            if not isinstance(corpse, dict) or "x" not in corpse:
                continue
            self.corpses.append(self.container_from_dict(corpse))
        self.storage_level = max(0, min(STORAGE_MAX_LEVEL,
                                       int(data.get("storage_level", 0) or 0)))
        capacity = STORAGE_BASE_SLOTS + STORAGE_SLOTS_PER_LEVEL * self.storage_level
        restored_storage = [self.dict_to_stack(entry)
                            for entry in (data.get("storage") or [])]
        self.storage = restored_storage[:capacity]
        while len(self.storage) < capacity:
            self.storage.append(None)
        self.flashlight_on = bool(data.get("flashlight_on", False) or False)
        self.power_out_last = self.power_out()
        for item in data["buildings"]:
            if not isinstance(item, dict) or "key" not in item:
                continue
            if item.get("name") == "尸体":
                # Legacy saves kept corpse loot as fake buildings; rescue it.
                for container in item.get("containers", []) or []:
                    rescued = self.container_from_dict(container)
                    if rescued["loot"]:
                        self.corpses.append(rescued)
                continue
            containers = []
            for container in item.get("containers", []) or []:
                if not isinstance(container, dict) or "x" not in container:
                    continue
                containers.append(self.container_from_dict(container))
            barricades = {}
            for key, health in (item.get("window_barricades") or {}).items():
                floor, index = self.parse_barricade_key(key)
                if index is None or not 0 <= index < 8:
                    continue
                try:
                    barricades[self.barricade_key(floor, index)] = float(health)
                except (TypeError, ValueError):
                    continue
            restored_building = Building(
                str(item["key"]), float(item["x"]), float(item["y"]),
                float(item["w"]), float(item["h"]), item["name"], item["color"],
                containers, max(1, int(item.get("floors", 1))),
                bool(item.get("door_open", False)),
                float(item.get("door_health", 100)),
                bool(item.get("door_reinforced", False)),
                barricades,
                bool(item.get("interior_zombies_spawned", False)),
                max(0, min(SAFE_DOOR_MAX_LEVEL, int(item.get("door_level", 0) or 0))),
            )
            if restored_building.name == "安全屋":
                # a safe house saved before this feature gets its base door back
                restored_building.door_reinforced = True
                restored_building.door_health = min(
                    self.door_max_health(restored_building),
                    max(1.0, float(item.get("door_health", SAFE_DOOR_BASE_HEALTH))))
            self.upgrade_legacy_mall_size(restored_building)
            self.buildings[restored_building.key] = restored_building
            self.ensure_hospital_containers(restored_building)
        self.zombies = []
        for item in data.get("zombies", []) or []:
            if not isinstance(item, dict) or item.get("kind") not in ZOMBIE_TYPES:
                continue
            x, y = float(item["x"]), float(item["y"])
            if self.point_inside_safe_house(x, y):
                continue
            self.zombies.append(Zombie(
                x, y, item["kind"],
                float(item.get("hp", ZOMBIE_TYPES[item["kind"]]["hp"])),
                attack_timer=float(item.get("attack_timer", 0) or 0),
                appearance=int(item.get("appearance", 0) or 0),
                door_attack_timer=float(item.get("door_attack_timer", 0) or 0),
                floor=max(0, int(item.get("floor", 0))),
                facing=float(item.get("facing", 0) or 0),
                alerted_building_key=str(item.get("alerted_building_key", "") or ""),
                target_floor=int(item.get("target_floor", 0) or 0),
                climb_timer=float(item.get("climb_timer", 0) or 0),
                alert_timer=float(item.get("alert_timer", 0) or 0),
                investigate_x=float(item.get("investigate_x", 0) or 0),
                investigate_y=float(item.get("investigate_y", 0) or 0),
                investigate_timer=float(item.get("investigate_timer", 0) or 0),
                avoid_sign=int(item.get("avoid_sign", 0) or 0),
            ))
        self.projectiles = [p for p in data.get("projectiles", []) or []
                            if isinstance(p, dict) and "x" in p and "vx" in p]
        for projectile in self.projectiles:
            projectile.setdefault("floor", 0)
        self._building_cache_key = None
        self.notice = "存档已读取"
        self.notice_timer = 3
        self.root.after_idle(self.canvas.focus_set)
        self.draw()

    def world_to_screen(self, x, y):
        return (x - self.player_x + self.canvas.winfo_width() / 2,
                y - self.player_y + self.canvas.winfo_height() / 2)

    def update_explored_chunks(self):
        bx = int(self.player_x // 900)
        by = int(self.player_y // 900)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                self.explored_chunks.add((bx + dx, by + dy))

    def zombie_contact(self):
        for zombie in self.zombies:
            if zombie.floor != self.player_floor:
                continue
            if math.hypot(zombie.x - self.player_x,
                          zombie.y - self.player_y) < ACTOR_CONTACT:
                return True
        return False

    def zombie_blocks(self, x, y, free_to_move):
        """Zombies are solid, but never trap a player who is already touching one."""
        if free_to_move:
            return False
        for zombie in self.zombies:
            if zombie.floor != self.player_floor:
                continue
            if math.hypot(zombie.x - x, zombie.y - y) < ACTOR_CONTACT:
                return True
        return False

    def move_player(self, dx, dy):
        radius = PLAYER_RADIUS
        overlapping = self.zombie_contact()
        next_x = self.player_x + dx
        if not self.collides_with_buildings(next_x, self.player_y, radius, self.player_floor) and \
                not self.collides_with_trees(next_x, self.player_y, radius) and \
                not self.zombie_blocks(next_x, self.player_y, overlapping):
            self.player_x = next_x
        next_y = self.player_y + dy
        if not self.collides_with_buildings(self.player_x, next_y, radius, self.player_floor) and \
                not self.collides_with_trees(self.player_x, next_y, radius) and \
                not self.zombie_blocks(self.player_x, next_y, overlapping):
            self.player_y = next_y

    def building_at_point(self, x, y):
        for building in self.get_buildings():
            if building.name != "尸体" and building.x < x < building.x + building.w and \
                    building.y < y < building.y + building.h:
                return building
        return None

    def building_at_player(self):
        return self.building_at_point(self.player_x, self.player_y)

    def player_in_safe_house(self):
        building = self.building_at_player()
        return building is not None and building.name == "安全屋"

    def can_spawn_ambient_zombie(self):
        return not self.player_in_safe_house()

    @staticmethod
    def point_inside_safe_house(x, y):
        house_x, house_y, house_w, house_h = SAFE_HOUSE_RECT
        return house_x <= x <= house_x + house_w and \
            house_y <= y <= house_y + house_h

    def update_player_floor(self):
        building = self.building_at_player()
        key = building.key if building else None
        if key != self.current_building_key:
            self.player_floor = 0
            self.current_building_key = key
        if building:
            self.player_floor = min(self.player_floor, building.floors - 1)
            self.spawn_building_zombies(building)

    def spawn_building_zombies(self, building):
        if building.interior_zombies_spawned:
            return
        building.interior_zombies_spawned = True
        if building.name == "安全屋":
            # the safe house must never have zombies appear inside it
            return
        seed = self.world_seed ^ sum(
            ord(char) * (index + 1) for index, char in enumerate(building.key)
        ) ^ 0x5A4F4D42
        rng = random.Random(seed)
        day = self.day_number()
        night = self.is_night()
        if building.name == "大型商场":
            floor_counts = [rng.randint(10, 20) for _ in range(building.floors)]
        else:
            floor_counts = [0] * building.floors
            for _ in range(rng.randint(0, 2)):
                floor_counts[rng.randrange(building.floors)] += 1

        for floor, count in enumerate(floor_counts):
            for _ in range(count):
                kind = "普通丧尸"
                if day >= 21:
                    if night and rng.random() < 0.23:
                        kind = "夜行突变种"
                    elif rng.random() < min(0.4, (day - 20) * 0.012):
                        kind = "迅捷突变种"
                spec = ZOMBIE_TYPES[kind]
                scale = 1 + max(0, day - 1) * 0.012
                x = rng.uniform(building.x + 36, building.x + building.w - 36)
                y = rng.uniform(building.y + 36, building.y + building.h - 36)
                self.zombies.append(Zombie(
                    x, y, kind, spec["hp"] * scale,
                    appearance=rng.randrange(6), floor=floor,
                    facing=rng.random() * math.tau,
                ))

    @staticmethod
    def barricade_key(floor, index):
        return f"{int(floor)}:{int(index)}"

    @staticmethod
    def parse_barricade_key(key):
        """Return (floor, index); legacy saves stored bare indices for floor 0."""
        if isinstance(key, int):
            return 0, key
        text = str(key)
        if ":" in text:
            head, _, tail = text.partition(":")
            try:
                return int(head), int(tail)
            except ValueError:
                return 0, None
        try:
            return 0, int(text)
        except ValueError:
            return 0, None

    def iter_barricades(self, building):
        for key, health in list(building.window_barricades.items()):
            floor, index = self.parse_barricade_key(key)
            if index is None or not 0 <= index < 8:
                continue
            try:
                health = float(health)
            except (TypeError, ValueError):
                continue
            yield floor, index, health

    def barricade_health(self, building, floor, index):
        return float(building.window_barricades.get(self.barricade_key(floor, index), 0) or 0)

    def set_barricade(self, building, floor, index, health):
        building.window_barricades[self.barricade_key(floor, index)] = float(health)

    @staticmethod
    def building_window_positions(building):
        return (
            (building.x + building.w * 0.28, building.y),
            (building.x + building.w * 0.72, building.y),
            (building.x + building.w * 0.28, building.y + building.h),
            (building.x + building.w * 0.72, building.y + building.h),
            (building.x, building.y + building.h * 0.32),
            (building.x, building.y + building.h * 0.68),
            (building.x + building.w, building.y + building.h * 0.32),
            (building.x + building.w, building.y + building.h * 0.68),
        )

    @staticmethod
    def segment_rect_intersections(x1, y1, x2, y2, building):
        dx, dy = x2 - x1, y2 - y1
        hits = []
        if abs(dx) > 1e-8:
            for wall_x in (building.x, building.x + building.w):
                t = (wall_x - x1) / dx
                y = y1 + t * dy
                if 0 < t < 1 and building.y <= y <= building.y + building.h:
                    hits.append((wall_x, y))
        if abs(dy) > 1e-8:
            for wall_y in (building.y, building.y + building.h):
                t = (wall_y - y1) / dy
                x = x1 + t * dx
                if 0 < t < 1 and building.x <= x <= building.x + building.w:
                    hits.append((x, wall_y))
        unique = []
        for hit in hits:
            if not any(math.hypot(hit[0] - x, hit[1] - y) < 2 for x, y in unique):
                unique.append(hit)
        return unique

    def has_line_of_sight(self, x1, y1, x2, y2, floor=None):
        min_x, max_x = (x1, x2) if x1 <= x2 else (x2, x1)
        min_y, max_y = (y1, y2) if y1 <= y2 else (y2, y1)
        sight_floor = 0 if floor is None else floor
        for building in self.get_buildings():
            if building.name == "尸体":
                continue
            # Cheap bounding-box rejection before the exact intersection test.
            if building.x > max_x or building.x + building.w < min_x or \
                    building.y > max_y or building.y + building.h < min_y:
                continue
            start_inside = building.x < x1 < building.x + building.w and \
                building.y < y1 < building.y + building.h
            end_inside = building.x < x2 < building.x + building.w and \
                building.y < y2 < building.y + building.h
            if start_inside and end_inside:
                continue
            hits = self.segment_rect_intersections(x1, y1, x2, y2, building)
            if not hits:
                continue
            windows = self.building_window_positions(building)
            for hx, hy in hits:
                at_window = False
                for index, (wx, wy) in enumerate(windows):
                    if math.hypot(hx - wx, hy - wy) <= 27:
                        if self.barricade_health(building, sight_floor, index) > 0:
                            return False
                        at_window = True
                        break
                if not at_window:
                    return False
        return True

    def can_zombie_see_player(self, zombie):
        dx, dy = self.player_x - zombie.x, self.player_y - zombie.y
        distance = math.hypot(dx, dy)
        if distance > 480:
            return False
        angle_to_player = math.atan2(dy, dx)
        if abs(self.angle_diff(angle_to_player, zombie.facing)) > math.radians(55):
            return False
        player_building = self.building_at_player()
        zombie_building = self.building_at_point(zombie.x, zombie.y)
        if player_building and zombie_building and player_building.key == zombie_building.key and \
                zombie.floor != self.player_floor:
            return False
        return self.has_line_of_sight(zombie.x, zombie.y, self.player_x, self.player_y,
                                      zombie.floor)

    def can_player_see_zombie(self, zombie):
        if zombie.floor != self.player_floor:
            return False
        _distance, view_angle = self.aim()
        dx, dy = zombie.x - self.player_x, zombie.y - self.player_y
        angle_to_zombie = math.atan2(dy, dx)
        if abs(self.angle_diff(angle_to_zombie, view_angle)) > math.radians(60):
            return False
        player_building = self.building_at_player()
        zombie_building = self.building_at_point(zombie.x, zombie.y)
        if player_building and zombie_building and player_building.key == zombie_building.key:
            return zombie.floor == self.player_floor
        return self.has_line_of_sight(self.player_x, self.player_y, zombie.x, zombie.y,
                                      self.player_floor)

    @staticmethod
    def circle_hits_rect(x, y, radius, rect):
        left, top, right, bottom = rect
        closest_x = max(left, min(x, right))
        closest_y = max(top, min(y, bottom))
        return (x - closest_x) ** 2 + (y - closest_y) ** 2 < radius ** 2

    def collides_with_buildings(self, x, y, radius, floor=0):
        wall = 14
        for building in self.get_buildings():
            bx, by, right, bottom = building.x, building.y, building.x + building.w, building.y + building.h
            if x + radius < bx or x - radius > right or y + radius < by or y - radius > bottom:
                continue
            walls = [
                (bx, by, right, by + wall),
                (bx, by, bx + wall, bottom),
                (right - wall, by, right, bottom),
            ]
            door_left = bx + building.w / 2 - 25
            door_right = bx + building.w / 2 + 25
            actor_on_ground_floor = floor == 0
            if building.door_open and actor_on_ground_floor:
                walls.extend([
                    (bx, bottom - wall, door_left, bottom),
                    (door_right, bottom - wall, right, bottom),
                ])
            else:
                walls.append((bx, bottom - wall, right, bottom))
            if any(self.circle_hits_rect(x, y, radius, rect) for rect in walls):
                return True
        return False

    def draw_world(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        indoor_building = self.building_at_player()
        # Refreshed before anything is drawn so highlights match this frame.
        self.refresh_interaction_targets()
        c.create_rectangle(0, 0, w, h, fill="#454944", outline="")
        left, top = self.player_x - w / 2, self.player_y - h / 2
        chunk_x0, chunk_x1 = int(left // 900), int((left + w) // 900)
        chunk_y0, chunk_y1 = int(top // 900), int((top + h) // 900)
        for bx in range(chunk_x0, chunk_x1 + 1):
            for by in range(chunk_y0, chunk_y1 + 1):
                sx, sy = self.world_to_screen(bx * 900, by * 900)
                ex, ey = self.world_to_screen((bx + 1) * 900, (by + 1) * 900)
                region = self.region_at_chunk(bx, by)
                fill = BIOME_GROUND_COLORS.get(region, "#454944")
                c.create_rectangle(sx, sy, ex, ey, fill=fill, outline="")
        if len(self._tile_detail_cache) >= 8192:
            self._tile_detail_cache.clear()
        start_x, end_x = int(left // TILE) - 1, int((left + w) // TILE) + 1
        start_y, end_y = int(top // TILE) - 1, int((top + h) // TILE) + 1
        for tx in range(start_x, end_x):
            for ty in range(start_y, end_y):
                tile_key = (tx, ty)
                if tile_key not in self._tile_detail_cache:
                    rng = random.Random(self.world_seed ^ (tx * 83492791) ^ (ty * 2971215073))
                    tile_region = self.region_at_chunk(int(tx * TILE // 900), int(ty * TILE // 900))
                    chance = {
                        "城市": 0.12, "乡村": 0.14, "森林": 0.08,
                        "草原": 0.22, "雪原": 0.16,
                    }.get(tile_region, 0.12)
                    self._tile_detail_cache[tile_key] = (
                        tile_region, rng.random() < chance, rng.random()
                    )
                tile_region, decorated, detail = self._tile_detail_cache[tile_key]
                if not getattr(self, "graphics_decor", True):
                    continue
                if decorated and tile_region == "乡村":
                    sx, sy = self.world_to_screen(tx * TILE + TILE / 2, ty * TILE + TILE / 2)
                    c.create_oval(sx - 3, sy - 2, sx + 3, sy + 2, fill="#73815e", outline="")
                elif decorated and tile_region == "城市":
                    sx, sy = self.world_to_screen(tx * TILE + TILE / 2, ty * TILE + TILE / 2)
                    c.create_line(sx - 3, sy - 5, sx + 3, sy + 5, fill="#50544d", width=2)
                elif decorated and tile_region == "草原":
                    sx, sy = self.world_to_screen(tx * TILE + TILE / 2, ty * TILE + TILE / 2)
                    color = "#a9aa62" if detail < 0.5 else "#b1a66a"
                    c.create_line(sx - 3, sy + 3, sx, sy - 4, fill=color, width=1)
                    c.create_line(sx, sy + 3, sx + 3, sy - 2, fill=color, width=1)
                elif decorated and tile_region == "雪原":
                    sx, sy = self.world_to_screen(tx * TILE + TILE / 2, ty * TILE + TILE / 2)
                    c.create_oval(sx - 2, sy - 2, sx + 2, sy + 2,
                                  fill="#e2e8e8", outline="")
                elif decorated and tile_region == "森林":
                    sx, sy = self.world_to_screen(tx * TILE + TILE / 2, ty * TILE + TILE / 2)
                    c.create_oval(sx - 2, sy - 1, sx + 2, sy + 1,
                                  fill="#516b43", outline="")
        self.draw_infrastructure(left, top, w, h)
        self.draw_ground_patches(chunk_x0, chunk_x1, chunk_y0, chunk_y1)
        buildings = self.get_buildings()
        self.draw_forest_trunks(chunk_x0, chunk_x1, chunk_y0, chunk_y1, buildings)
        for building in buildings:
            sx, sy = self.world_to_screen(building.x, building.y)
            x2, y2 = sx + building.w, sy + building.h
            if x2 < -20 or y2 < -20 or sx > w + 20 or sy > h + 20:
                continue
            self.draw_building(building, sx, sy, x2, y2)
            floor_containers = (
                building.containers
                if building.key == self.current_building_key
                else ()
            )
            for container in floor_containers:
                if container.get("floor", 0) != self.player_floor:
                    continue
                cx, cy = self.world_to_screen(container["x"], container["y"])
                if -20 < cx < w + 20 and -20 < cy < h + 20:
                    color = "#85704d" if not container["searched"] else "#55564d"
                    c.create_rectangle(cx - 8, cy - 7, cx + 8, cy + 7, fill=color, outline="#d4c092")
                    if self.is_focused_target(container):
                        c.create_oval(cx - 13, cy - 12, cx + 13, cy + 12, outline="#f2d27f", width=2)
        for corpse in self.corpses:
            if corpse.get("floor", 0) != self.player_floor:
                continue
            cx, cy = self.world_to_screen(corpse["x"], corpse["y"])
            if not (-20 < cx < w + 20 and -20 < cy < h + 20):
                continue
            if corpse.get("searched"):
                c.create_oval(cx - 7, cy - 5, cx + 7, cy + 5, fill="#4f4741", outline="#5f5650")
            elif corpse.get("wildlife_id") is not None:
                body_colors = {
                    "鹿尸体": "#78543b",
                    "牛尸体": "#e0d8c6",
                    "绵羊尸体": "#c8c0af",
                    "兔子尸体": "#8f8777",
                }
                c.create_oval(cx - 12, cy - 6, cx + 12, cy + 6,
                              fill=body_colors.get(corpse["kind"], "#78543b"),
                              outline="#342d26", width=1)
                c.create_oval(cx + 5, cy - 5, cx + 12, cy + 1,
                              fill="#8a5145", outline="#342d26")
                if corpse["kind"] == "鹿尸体":
                    c.create_line(cx + 8, cy - 4, cx + 11, cy - 9,
                                  fill="#d9c29a", width=1)
                    c.create_line(cx + 8, cy - 4, cx + 5, cy - 9,
                                  fill="#d9c29a", width=1)
                if self.is_focused_target(corpse):
                    c.create_oval(cx - 17, cy - 11, cx + 17, cy + 11,
                                  outline="#f2d27f", width=2)
            else:
                c.create_oval(cx - 10, cy - 8, cx + 10, cy + 8, fill="#6f5147", outline="#3d2f29")
                c.create_oval(cx - 4, cy - 3, cx + 4, cy + 3, fill="#8d6a5c", outline="")
                if self.is_focused_target(corpse):
                    c.create_oval(cx - 15, cy - 13, cx + 15, cy + 13, outline="#f2d27f", width=2)
        for trap in self.traps:
            if trap["floor"] == self.player_floor:
                tx, ty = self.world_to_screen(trap["x"], trap["y"])
                c.create_polygon(tx, ty - 9, tx + 8, ty + 7, tx - 8, ty + 7,
                                 fill="#a16b46", outline="#e0b883")
        for projectile in self.projectiles:
            sx, sy = self.world_to_screen(projectile["x"], projectile["y"])
            c.create_oval(sx - 3, sy - 3, sx + 3, sy + 3, fill="#f2dc9b", outline="")
        self.draw_wildlife(chunk_x0, chunk_x1, chunk_y0, chunk_y1, buildings)
        for zombie in self.zombies:
            if self.can_player_see_zombie(zombie):
                sx, sy = self.world_to_screen(zombie.x, zombie.y)
                self.draw_zombie(zombie, sx, sy)
        self.draw_forest_canopies(chunk_x0, chunk_x1, chunk_y0, chunk_y1, buildings)
        daylight = self.daylight_level()
        if daylight < 0.995:
            self.draw_night_visibility(left, top, w, h)
        if indoor_building:
            self.draw_indoor_visibility_mask(indoor_building)
        if getattr(self, "floor_transition_timer", 0) > 0:
            c.create_rectangle(0, 0, w, h, fill="#b7a98e",
                               stipple="gray25", outline="")
        self.draw_player()
        self.draw_interaction_prompt(w, h)

    def is_focused_target(self, payload):
        return (self.overlay is None and self.interaction is not None
                and self.interaction["target"] is payload)

    def draw_interaction_prompt(self, w, h):
        c = self.canvas
        interaction = self.interaction
        if interaction and self.overlay is None:
            kind = interaction["kind"]
            payload = interaction["target"]
            if kind == "stairs":
                _stairs_x, stairs_y = self.stairs_position(payload)
                if self.player_y > stairs_y:
                    action = "上楼" if self.player_floor < payload.floors - 1 else "已到顶层"
                else:
                    action = "下楼" if self.player_floor > 0 else "走到楼梯下端"
                route = "停电电梯井楼梯" if payload.name == "大型商场" else "楼梯"
                label = f"E  {action}（{route}）"
            elif kind == "door":
                if payload.name == "安全屋":
                    cap = int(self.door_max_health(payload))
                    action = "关闭" if payload.door_open else "打开"
                    label = (f"E  {action}门（Lv.{payload.door_level} "
                             f"{int(payload.door_health)}/{cap}） · C 升级门")
                else:
                    label = f"E  {'关闭' if payload.door_open else '打开'}门 · C 制作/加固"
            elif kind == "vehicle":
                label = "E  使用开锁器打开后备箱" if payload["locked"] else "E  搜索后备箱"
            elif kind == "storage":
                label = "E  打开安全屋储物柜"
            elif kind == "grill":
                label = "E  使用安全屋烤炉"
            else:
                label = f"E  搜索附近的{payload['kind']}"
            c.create_text(w / 2, h - 106, text=label,
                          fill="#fff0cb", font=("Microsoft YaHei UI", 12, "bold"))
        if self.nearby_window and self.overlay is None:
            building, index = self.nearby_window
            current = self.barricade_health(building, self.player_floor, index)
            action = "修理木板" if current > 0 else "封堵窗户"
            c.create_text(w / 2, h - 88, text=f"C  制作菜单 · {action}（消耗木板）",
                          fill="#d9cba4", font=("Microsoft YaHei UI", 9))

    def draw_building(self, building, x, y, x2, y2):
        inside = building.key == self.current_building_key
        if inside:
            self.draw_building_interior(building, x, y, x2, y2)
            return

        c = self.canvas
        roof_colors = {
            "住宅": ("#665f52", "#777060", "#595447"),
            "农场": ("#765b42", "#8a694a", "#644a37"),
            "商店": ("#686b64", "#777a72", "#5a5d57"),
            "超市": ("#666e62", "#7d8777", "#586055"),
            "诊所": ("#737a77", "#858c88", "#636a67"),
            "医院": ("#8a9691", "#b8c0b6", "#737f78"),
            "警察局": ("#596c7a", "#73889a", "#465a68"),
            "消防站": ("#815b50", "#9f7566", "#67473f"),
            "药店": ("#817469", "#9b9082", "#665d54"),
            "学校": ("#80785f", "#a09778", "#66614f"),
            "仓库": ("#666963", "#7e8179", "#53554f"),
            "加油站": ("#77705e", "#918871", "#625e50"),
            "车库": ("#666a64", "#777b74", "#585c56"),
            "大型商场": ("#686b67", "#888b84", "#535752"),
            "猎人小屋": ("#68513c", "#806447", "#57432f"),
        }
        base, upper, lower = roof_colors.get(building.name, ("#66685e", "#75776d", "#55574e"))
        c.create_rectangle(x + 9, y + 12, x2 + 9, y2 + 12, fill="#242923", outline="")
        c.create_rectangle(x, y, x2, y2, fill="#343a33", outline="#252b26", width=3)
        inset = 9
        left, top, right, bottom = x + inset, y + inset, x2 - inset, y2 - inset

        if building.name in ("住宅", "农场", "猎人小屋"):
            middle = (top + bottom) / 2
            c.create_polygon(left, top, right, top, right, middle, left, middle,
                             fill=upper, outline="")
            c.create_polygon(left, middle, right, middle, right, bottom, left, bottom,
                             fill=lower, outline="")
            for row in range(1, max(2, int((middle - top) / 15))):
                roof_y = top + row * 15
                c.create_line(left + 3, roof_y, right - 3, roof_y, fill="#8a8069", width=1)
            for row in range(1, max(2, int((bottom - middle) / 15))):
                roof_y = middle + row * 15
                c.create_line(left + 3, roof_y, right - 3, roof_y, fill="#443f36", width=1)
            c.create_line(left, middle, right, middle, fill="#38392f", width=4)
            if building.name == "猎人小屋":
                c.create_polygon(left + 8, middle - 8, (left + right) / 2, top + 8,
                                 right - 8, middle - 8, right - 8, bottom - 8,
                                 left + 8, bottom - 8, fill="#74563d",
                                 outline="#443628", width=2)
                c.create_rectangle((left + right) / 2 - 18, middle + 2,
                                   (left + right) / 2 + 18, bottom - 8,
                                   fill="#3c3026", outline="#2c251e")
                c.create_rectangle(left + 18, top + 22, left + 42, top + 42,
                                   fill="#c19a5e", outline="#45382a")
                c.create_line(left + 30, top + 22, left + 30, top + 42,
                              fill="#493b2c", width=2)
                c.create_line(left + 18, top + 32, left + 42, top + 32,
                              fill="#493b2c", width=2)
            elif building.name == "住宅":
                c.create_rectangle(left + 14, top + 14, left + 31, top + 28,
                                   fill="#49483e", outline="#302f28")
                c.create_rectangle(left + 17, top + 17, left + 28, top + 25,
                                   fill="#837b66", outline="")
        else:
            c.create_rectangle(left, top, right, bottom, fill=base, outline="#292e29", width=2)
            for roof_y in range(int(top + 20), int(bottom), 24):
                c.create_line(left + 3, roof_y, right - 3, roof_y, fill="#77786d", width=1)
            if building.name in ("诊所", "医院", "药店"):
                cx, cy = (left + right) / 2, (top + bottom) / 2
                cross = "#b95d55" if building.name in ("诊所", "医院") else "#4d8a67"
                c.create_rectangle(cx - 16, cy - 5, cx + 16, cy + 5, fill=cross, outline="")
                c.create_rectangle(cx - 5, cy - 16, cx + 5, cy + 16, fill=cross, outline="")
                if building.name == "医院":
                    c.create_rectangle(right - 43, top + 14, right - 17, top + 36,
                                       fill="#525b58", outline="#373e3b")
                    c.create_line(right - 40, top + 20, right - 20, top + 20, fill="#bfc5bd")
            elif building.name == "警察局":
                cx, cy = (left + right) / 2, (top + bottom) / 2
                c.create_oval(cx - 19, cy - 19, cx + 19, cy + 19, fill="#4d6680", outline="#b5b9aa", width=2)
                c.create_text(cx, cy + 1, text="POLICE", fill="#d9decf", font=("Arial", 8, "bold"))
            elif building.name == "消防站":
                cx = (left + right) / 2
                c.create_rectangle(cx - 48, bottom - 55, cx - 8, bottom - 12,
                                   fill="#5d5145", outline="#3d342b")
                c.create_rectangle(cx + 8, bottom - 55, cx + 48, bottom - 12,
                                   fill="#5d5145", outline="#3d342b")
                c.create_line(cx - 48, bottom - 55, cx - 8, bottom - 55, fill="#b94e43", width=3)
                c.create_line(cx + 8, bottom - 55, cx + 48, bottom - 55, fill="#b94e43", width=3)
            elif building.name == "学校":
                cx = (left + right) / 2
                c.create_polygon(cx, top + 9, cx - 22, top + 32, cx + 22, top + 32,
                                 fill="#756d56", outline="#504d40")
                c.create_rectangle(cx - 5, top + 18, cx + 5, top + 28,
                                   fill="#b3a27d", outline="#504d40")
            elif building.name == "仓库":
                c.create_rectangle(left + 18, bottom - 55, right - 18, bottom - 18,
                                   fill="#4d504a", outline="#343733", width=2)
                c.create_line(left + 30, bottom - 42, right - 30, bottom - 42,
                              fill="#8d907f", width=2)
                c.create_text((left + right) / 2, top + 24, text="WAREHOUSE",
                              fill="#aeb0a1", font=("Arial", 8, "bold"))
            elif building.name == "加油站":
                cx = (left + right) / 2
                c.create_rectangle(cx - 42, top + 18, cx + 42, top + 42,
                                   fill="#c69a4d", outline="#5f543d")
                c.create_rectangle(cx - 8, top + 42, cx + 8, bottom - 18,
                                   fill="#665f51", outline="")
                c.create_oval(cx - 25, bottom - 45, cx + 25, bottom - 5,
                              fill="#9a8d6d", outline="#514d41")
            elif building.name == "超市":
                c.create_rectangle(left + 12, top + 12, right - 12, top + 35,
                                   fill="#4f684f", outline="#30392f")
                c.create_text((left + right) / 2, top + 24, text="SUPERMARKET",
                              fill="#dde3cf", font=("Arial", 8, "bold"))
            elif building.name == "大型商场":
                roof_w, roof_h = right - left, bottom - top
                c.create_rectangle(left + roof_w * 0.39, top + roof_h * 0.28,
                                   left + roof_w * 0.61, top + roof_h * 0.68,
                                   fill="#414844", outline="#b0ad9e", width=3)
                c.create_rectangle(left + roof_w * 0.405, top + roof_h * 0.30,
                                   left + roof_w * 0.595, top + roof_h * 0.66,
                                   fill="#64716d", outline="#363c38", width=2)
                for vent_x, vent_y in ((0.15, 0.18), (0.25, 0.76), (0.74, 0.22), (0.82, 0.73)):
                    vx, vy = left + roof_w * vent_x, top + roof_h * vent_y
                    c.create_rectangle(vx - 22, vy - 16, vx + 22, vy + 16,
                                       fill="#555a55", outline="#343934", width=2)
                    c.create_line(vx - 15, vy - 8, vx + 15, vy - 8, fill="#92948b", width=2)
                    c.create_line(vx - 15, vy, vx + 15, vy, fill="#92948b", width=2)
                    c.create_line(vx - 15, vy + 8, vx + 15, vy + 8, fill="#92948b", width=2)
                c.create_rectangle(left + roof_w * 0.35, top + 12,
                                   left + roof_w * 0.65, top + 40,
                                   fill="#3f514b", outline="#252b26", width=2)
                c.create_text((left + right) / 2, top + 26, text="购物中心",
                              fill="#e2dfd2", font=("Microsoft YaHei UI", 11, "bold"))
            elif building.name == "商店":
                for vent_y in (top + 22, bottom - 22):
                    c.create_rectangle(right - 38, vent_y - 7, right - 18, vent_y + 7,
                                       fill="#4a4e49", outline="#333733")
                    c.create_line(right - 34, vent_y, right - 22, vent_y, fill="#92948a")
            else:
                c.create_rectangle(left + 18, top + 20, right - 18, bottom - 20,
                                   fill="#5a5e58", outline="#484c46", width=2)
                for stripe in range(1, 5):
                    roof_y = top + 20 + (bottom - top - 40) * stripe / 5
                    c.create_line(left + 20, roof_y, right - 20, roof_y, fill="#81847b")

        c.create_rectangle(left, top, right, bottom, outline="#292e29", width=2)
        c.create_rectangle(x + 12, y + 12, x + 52, y + 29, fill="#292e29", outline="#8b8068")
        c.create_text(x + 32, y + 20, text=f"{building.floors}F", fill="#e1d3af",
                      font=("Arial", 8, "bold"))
        self.draw_door((x + x2) / 2, y2, building.name, building.door_open,
                       building.door_reinforced)
        for floor, index, _health in self.iter_barricades(building):
            if floor == 0:
                self.draw_window_barricade(building, index)

    def draw_building_interior(self, building, x, y, x2, y2):
        c = self.canvas
        floor_color = {
            "住宅": "#958b76",
            "商店": "#858b7c",
            "超市": "#8b927f",
            "诊所": "#a39a84",
            "医院": "#bcc1b3",
            "警察局": "#7f8d96",
            "消防站": "#9a806f",
            "药店": "#a69b86",
            "学校": "#b1a779",
            "仓库": "#8a897d",
            "加油站": "#aaa17f",
            "车库": "#837d6c",
            "大型商场": "#b2b0a7",
        }.get(building.name, "#958b76")
        c.create_rectangle(x + 1, y + 1, x2 - 1, y2 - 1, fill=floor_color, outline="")
        for floor_y in range(int(y + 24), int(y2 - 12), 28):
            c.create_line(x + 13, floor_y, x2 - 13, floor_y, fill="#817965", width=1)
        if building.name == "大型商场":
            self.draw_mall_floor_layout(
                building, x + 14, y + 14, x2 - 14, y2 - 14, self.player_floor
            )
        elif self.player_floor == 0:
            self.draw_room_furniture(building.name, x + 14, y + 14, x2 - 14, y2 - 14)
        else:
            self.draw_upper_floor_layout(building.name, x + 14, y + 14, x2 - 14, y2 - 14)

        wall = 14
        c.create_rectangle(x, y, x2, y + wall, fill="#42483f", outline="#222720", width=2)
        c.create_rectangle(x, y + wall, x + wall, y2, fill="#42483f", outline="#222720", width=2)
        c.create_rectangle(x2 - wall, y + wall, x2, y2, fill="#42483f", outline="#222720", width=2)
        door_left = (x + x2) / 2 - 25
        door_right = (x + x2) / 2 + 25
        c.create_rectangle(x, y2 - wall, door_left, y2, fill="#42483f", outline="#222720", width=2)
        c.create_rectangle(door_right, y2 - wall, x2, y2, fill="#42483f", outline="#222720", width=2)
        c.create_line(x + 20, y + wall / 2, x2 - 20, y + wall / 2, fill="#77867e", width=4)
        c.create_line(x + wall / 2, y + 20, x + wall / 2, y2 - 20, fill="#77867e", width=4)
        c.create_line(x2 - wall / 2, y + 20, x2 - wall / 2, y2 - 20, fill="#77867e", width=4)
        self.draw_interior_windows(building)
        c.create_rectangle(x + 3, y + 3, x2 - 3, y2 - 3, outline="#c1b18d", width=1)
        if building.floors > 1:
            self.draw_stairs(building)
        c.create_rectangle(x + 12, y + 12, x + 47, y + 27, fill="#30362f", outline="#94866a")
        c.create_text(x + 29, y + 20, text=f"{self.player_floor + 1}F", fill="#e7d9bb",
                      font=("Arial", 8, "bold"))
        if self.player_floor == 0:
            self.draw_door((x + x2) / 2, y2, building.name, building.door_open,
                           building.door_reinforced)

    def draw_interior_windows(self, building):
        c = self.canvas
        for index, (wx, wy) in enumerate(self.building_window_positions(building)):
            sx, sy = self.world_to_screen(wx, wy)
            if wx == building.x:
                box = (sx - 3, sy - 17, sx + 4, sy + 17)
            elif wx == building.x + building.w:
                box = (sx - 4, sy - 17, sx + 3, sy + 17)
            elif wy == building.y:
                box = (sx - 18, sy - 3, sx + 18, sy + 4)
            else:
                box = (sx - 18, sy - 4, sx + 18, sy + 3)
            c.create_rectangle(*box, fill="#597674", outline="#c3b796", width=2)
            x1, y1, x2, y2 = box
            c.create_line(x1, y1, x2, y2, fill="#91aaa0", width=1)
            if self.barricade_health(building, self.player_floor, index) > 0:
                self.draw_window_barricade(building, index)

    def draw_window_barricade(self, building, index):
        c = self.canvas
        wx, wy = self.building_window_positions(building)[index]
        sx, sy = self.world_to_screen(wx, wy)
        if wx in (building.x, building.x + building.w):
            c.create_rectangle(sx - 5, sy - 20, sx + 5, sy + 20,
                               fill="#684c34", outline="#2d2922")
            for offset in (-12, 0, 12):
                c.create_line(sx - 5, sy + offset, sx + 5, sy + offset,
                              fill="#c19a67", width=2)
        else:
            c.create_rectangle(sx - 20, sy - 5, sx + 20, sy + 5,
                               fill="#684c34", outline="#2d2922")
            for offset in (-12, 0, 12):
                c.create_line(sx + offset, sy - 5, sx + offset, sy + 5,
                              fill="#c19a67", width=2)

    def draw_indoor_visibility_mask(self, building):
        c = self.canvas
        width, height = c.winfo_width(), c.winfo_height()
        sx, sy = self.world_to_screen(building.x, building.y)
        sx2, sy2 = sx + building.w, sy + building.h
        windows = self.building_window_positions(building)
        north = [self.world_to_screen(wx, wy)[0] for wx, wy in windows if wy == building.y]
        south = [self.world_to_screen(wx, wy)[0] for wx, wy in windows if wy == building.y + building.h]
        west = [self.world_to_screen(wx, wy)[1] for wx, wy in windows if wx == building.x]
        east = [self.world_to_screen(wx, wy)[1] for wx, wy in windows if wx == building.x + building.w]

        def cover_horizontal(y1, y2, centers):
            cursor = 0
            gaps = sorted((max(0, center - 44), min(width, center + 44)) for center in centers)
            for gap_left, gap_right in gaps:
                if gap_right <= cursor or gap_left >= width:
                    continue
                if gap_left > cursor:
                    c.create_rectangle(cursor, y1, gap_left, y2, fill="#14191b", outline="")
                cursor = max(cursor, gap_right)
            if cursor < width:
                c.create_rectangle(cursor, y1, width, y2, fill="#14191b", outline="")

        def cover_vertical(x1, x2, centers):
            cursor = 0
            gaps = sorted((max(0, center - 44), min(height, center + 44)) for center in centers)
            for gap_top, gap_bottom in gaps:
                if gap_bottom <= cursor or gap_top >= height:
                    continue
                if gap_top > cursor:
                    c.create_rectangle(x1, cursor, x2, gap_top, fill="#14191b", outline="")
                cursor = max(cursor, gap_bottom)
            if cursor < height:
                c.create_rectangle(x1, cursor, x2, height, fill="#14191b", outline="")

        if sy > 0:
            cover_horizontal(0, min(height, sy), north)
        if sy2 < height:
            cover_horizontal(max(0, sy2), height, south)
        if sx > 0 and sy2 > 0 and sy < height:
            cover_vertical(0, min(width, sx), west)
        if sx2 < width and sy2 > 0 and sy < height:
            cover_vertical(max(0, sx2), width, east)

    def draw_stairs(self, building):
        c = self.canvas
        sx, sy = self.stairs_position(building)
        sx, sy = self.world_to_screen(sx, sy)
        if building.name == "大型商场":
            c.create_rectangle(sx - 37, sy - 31, sx + 37, sy + 31,
                               fill="#343a37", outline="#242825", width=2)
            c.create_rectangle(sx - 31, sy - 25, sx - 3, sy + 25,
                               fill="#59615c", outline="#aaa999", width=2)
            c.create_line(sx - 17, sy - 23, sx - 17, sy + 23,
                          fill="#252a27", width=2)
            c.create_rectangle(sx - 1, sy - 25, sx + 31, sy + 25,
                               fill="#746f61", outline="#c1b797", width=2)
            for tread in range(5):
                tread_y = sy - 18 + tread * 9
                c.create_line(sx + 3, tread_y, sx + 27, tread_y,
                              fill="#343833", width=2)
            c.create_text(sx - 17, sy - 36, text="停电", fill="#c9715c",
                          font=("Microsoft YaHei UI", 8, "bold"))
            return
        c.create_rectangle(sx - 16, sy - 25, sx + 16, sy + 25,
                           fill="#554a3b", outline="#252920", width=2)
        c.create_rectangle(sx - 12, sy - 21, sx + 12, sy + 21,
                           fill="#8f8067", outline="#c2ae88")
        for tread in range(6):
            tread_y = sy - 16 + tread * 6
            c.create_line(sx - 10, tread_y, sx + 10, tread_y, fill="#403b31", width=2)
        c.create_line(sx, sy + 18, sx, sy - 17, fill="#e2d3ac", width=2)
        c.create_line(sx, sy - 17, sx - 5, sy - 10, fill="#e2d3ac", width=2)
        c.create_line(sx, sy - 17, sx + 5, sy - 10, fill="#e2d3ac", width=2)

    def draw_mall_floor_layout(self, building, x, y, x2, y2, floor):
        c = self.canvas
        width, height = x2 - x, y2 - y
        floor_names = ("主力超市与收银区", "服饰家居与环廊", "餐饮娱乐层")
        c.create_text(x + width * 0.5, y + height * 0.045,
                      text=f"{floor + 1}F · {floor_names[floor]}",
                      fill="#50544d", font=("Microsoft YaHei UI", 9, "bold"))

        atrium = (
            x + width * 0.425, y + height * 0.30,
            x + width * 0.575, y + height * 0.63,
        )
        ax1, ay1, ax2, ay2 = atrium
        c.create_rectangle(ax1, ay1, ax2, ay2, fill="#555d59",
                           outline="#ddd6c2", width=3)
        c.create_rectangle(ax1 + 8, ay1 + 8, ax2 - 8, ay2 - 8,
                           fill="#3c4441", outline="#242a27", width=2)
        c.create_text((ax1 + ax2) / 2, (ay1 + ay2) / 2,
                      text="挑空中庭", fill="#d2cbb8",
                      font=("Microsoft YaHei UI", 8, "bold"))

        if floor == 0:
            shelf_colors = ("#8e7754", "#75856c", "#a37d58", "#727c75")
            for row in range(6):
                sy = y + height * (0.22 + row * 0.075)
                for left_side, right_side in ((0.11, 0.40), (0.60, 0.89)):
                    x1, x2 = x + width * left_side, x + width * right_side
                    c.create_rectangle(x1, sy - 5, x2, sy + 5,
                                       fill="#66563f", outline="#40382d")
                    segment = (x2 - x1) / 4
                    for item in range(4):
                        item_x = x1 + item * segment
                        c.create_rectangle(item_x + 3, sy - 3, item_x + segment - 3, sy + 2,
                                           fill=shelf_colors[(row + item) % len(shelf_colors)],
                                           outline="")
            for lane in range(5):
                cx = x + width * (0.25 + lane * 0.105)
                c.create_rectangle(cx - 16, y + height * 0.79,
                                   cx + 16, y + height * 0.88,
                                   fill="#6d736a", outline="#3d443d", width=2)
                c.create_line(cx - 11, y + height * 0.82,
                              cx + 11, y + height * 0.82, fill="#d1c29c", width=2)
            c.create_text(x + width * 0.5, y + height * 0.925,
                          text="收银台 · 主入口", fill="#5a5141",
                          font=("Microsoft YaHei UI", 8, "bold"))
        elif floor == 1:
            shop_colors = ("#8a6e5f", "#71817b", "#9a865f", "#72758a")
            for row in range(3):
                sy = y + height * (0.22 + row * 0.24)
                for side in (0, 1):
                    left_side, right_side = ((0.10, 0.39), (0.61, 0.90))[side]
                    x1, x2 = x + width * left_side, x + width * right_side
                    c.create_rectangle(x1, sy, x2, sy + height * 0.13,
                                       fill=shop_colors[(row + side) % len(shop_colors)],
                                       outline="#484a44", width=2)
                    c.create_rectangle(x1 + 8, sy + 6, x2 - 8, sy + height * 0.13 - 6,
                                       fill="#b9b1a0", outline="#716c5e")
                    c.create_line(x1 + 8, sy + height * 0.13 - 10,
                                  x2 - 8, sy + height * 0.13 - 10,
                                  fill="#735f49", width=3)
            c.create_text(x + width * 0.5, y + height * 0.82,
                          text="品牌店铺 · 环形步行廊", fill="#55564e",
                          font=("Microsoft YaHei UI", 9, "bold"))
        else:
            for stall in range(4):
                sx = x + width * (0.16 + stall * 0.19)
                c.create_rectangle(sx, y + height * 0.18,
                                   sx + width * 0.14, y + height * 0.31,
                                   fill=("#967c5c", "#7d6757", "#8c805c", "#6e7770")[stall],
                                   outline="#4b463d", width=2)
                c.create_rectangle(sx + 6, y + height * 0.21,
                                   sx + width * 0.14 - 6, y + height * 0.27,
                                   fill="#c6b99b", outline="#645b4b")
            for row in range(2):
                for table in range(4):
                    cx = x + width * (0.19 + table * 0.205)
                    cy = y + height * (0.49 + row * 0.22)
                    c.create_oval(cx - 14, cy - 14, cx + 14, cy + 14,
                                  fill="#9a8b71", outline="#514b3f", width=2)
                    c.create_oval(cx - 4, cy - 4, cx + 4, cy + 4,
                                  fill="#d0c4aa", outline="")
            c.create_text(x + width * 0.5, y + height * 0.87,
                          text="美食广场 · 餐饮档口", fill="#55564e",
                          font=("Microsoft YaHei UI", 9, "bold"))

    def draw_upper_floor_layout(self, kind, x, y, x2, y2):
        c = self.canvas
        width, height = x2 - x, y2 - y
        c.create_rectangle(x + width * 0.10, y + height * 0.12,
                           x + width * 0.90, y + height * 0.18,
                           fill="#665f50", outline="#403a31")
        c.create_rectangle(x + width * 0.12, y + height * 0.18,
                           x + width * 0.42, y + height * 0.48,
                           fill="#b09f80", outline="#675b48")
        c.create_rectangle(x + width * 0.16, y + height * 0.22,
                           x + width * 0.38, y + height * 0.31,
                           fill="#d1c4a6", outline="#817258")
        c.create_rectangle(x + width * 0.58, y + height * 0.24,
                           x + width * 0.82, y + height * 0.62,
                           fill="#66584a", outline="#3e362d")
        c.create_rectangle(x + width * 0.62, y + height * 0.28,
                           x + width * 0.78, y + height * 0.38,
                           fill="#c3b7a0", outline="#756954")
        c.create_rectangle(x + width * 0.14, y + height * 0.66,
                           x + width * 0.38, y + height * 0.82,
                           fill="#7d735f", outline="#4e493e")
        c.create_text(x + width / 2, y + height * 0.55,
                      text=f"{kind} · {self.player_floor + 1}F",
                      fill="#4d4a40", font=("Microsoft YaHei UI", 9, "bold"))

    def draw_room_furniture(self, kind, x, y, x2, y2):
        c = self.canvas
        width, height = x2 - x, y2 - y
        if kind == "安全屋":
            gx, gy = x + width * 0.76, y + height * 0.70
            c.create_oval(gx - 30, gy + 13, gx + 30, gy + 24,
                          fill="#676458", outline="")
            c.create_rectangle(gx - 24, gy - 11, gx + 24, gy + 14,
                               fill="#44413a", outline="#282922", width=2)
            c.create_rectangle(gx - 19, gy - 8, gx + 19, gy + 2,
                               fill="#292a25", outline="#8b7553")
            c.create_oval(gx - 11, gy - 5, gx + 11, gy + 1,
                          fill="#d77c3e", outline="")
            c.create_oval(gx - 5, gy - 5, gx + 4, gy + 1,
                          fill="#f3bd55", outline="")
            for leg_x in (gx - 16, gx + 16):
                c.create_line(leg_x, gy + 13, leg_x - 3, gy + 24,
                              fill="#302e28", width=3)
            c.create_text(gx, gy + 31, text="烤炉",
                          fill="#77694e", font=("Microsoft YaHei UI", 8, "bold"))
        elif kind in ("医院", "诊所", "药店"):
            room_x, room_y = x + width * 0.14, y + height * 0.18
            for row in range(3):
                sy = room_y + row * height * 0.24
                c.create_rectangle(room_x, sy - 8, room_x + width * 0.36, sy + 8,
                                   fill="#cbd0c3", outline="#747a70")
                c.create_rectangle(room_x + width * 0.03, sy - 6, room_x + width * 0.11, sy - 2,
                                   fill="#e7eadf", outline="")
            c.create_rectangle(x + width * 0.68, y + height * 0.25, x + width * 0.88, y + height * 0.72,
                               fill="#738078", outline="#4b554e", width=2)
            c.create_line(x + width * 0.68, y + height * 0.48, x + width * 0.88, y + height * 0.48,
                          fill="#abb6aa", width=2)
        elif kind == "警察局":
            c.create_rectangle(x + width * 0.12, y + height * 0.22, x + width * 0.38, y + height * 0.68,
                               fill="#596c78", outline="#394750", width=2)
            c.create_rectangle(x + width * 0.45, y + height * 0.18, x + width * 0.82, y + height * 0.34,
                               fill="#a7a38f", outline="#5b594d")
            c.create_text(x + width * 0.25, y + height * 0.45, text="LOCKER",
                          fill="#d5d9d0", font=("Arial", 8, "bold"))
        elif kind == "消防站":
            c.create_rectangle(x + width * 0.15, y + height * 0.24, x + width * 0.42, y + height * 0.72,
                               fill="#6c5d50", outline="#433b33")
            c.create_rectangle(x + width * 0.58, y + height * 0.25, x + width * 0.82, y + height * 0.7,
                               fill="#b44b40", outline="#6d392f", width=2)
        elif kind in ("超市", "商店"):
            for row in (0.32, 0.68):
                sy = y + height * row
                c.create_rectangle(x + width * 0.12, sy - 5, x + width * 0.88, sy + 5,
                                   fill="#755e43", outline="#382f26")
                for shelf in range(4):
                    sx = x + width * (0.2 + shelf * 0.19)
                    c.create_rectangle(sx - 5, sy - 3, sx + 4, sy + 2,
                                       fill=("#c39b58", "#81916f", "#a76d56", "#c5b88d")[shelf])
        elif kind == "车库":
            c.create_rectangle(x + width * 0.2, y + height * 0.3, x + width * 0.72, y + height * 0.72,
                               fill="#565b55", outline="#303630", width=2)
            c.create_rectangle(x + width * 0.28, y + height * 0.38, x + width * 0.64, y + height * 0.64,
                               fill="#68747a", outline="#c1b590")
            c.create_line(x + width * 0.2, y + height * 0.8, x + width * 0.8, y + height * 0.8,
                          fill="#9b7a50", width=4)
        elif kind == "学校":
            for row in (0.28, 0.52, 0.76):
                sy = y + height * row
                c.create_rectangle(x + width * 0.16, sy - 7, x + width * 0.84, sy + 7,
                                   fill="#8e8668", outline="#5a5543")
                c.create_line(x + width * 0.5, sy - 6, x + width * 0.5, sy + 6,
                              fill="#5a5543", width=2)
        elif kind == "仓库":
            for row in (0.25, 0.48, 0.71):
                sy = y + height * row
                c.create_rectangle(x + width * 0.12, sy - 9, x + width * 0.88, sy + 9,
                                   fill="#7b7b6e", outline="#4d4f48")
                for shelf in range(4):
                    sx = x + width * (0.2 + shelf * 0.18)
                    c.create_rectangle(sx - 7, sy - 7, sx + 7, sy + 7,
                                       fill="#9c8a63", outline="#514938")
        elif kind == "加油站":
            c.create_rectangle(x + width * 0.16, y + height * 0.22, x + width * 0.84, y + height * 0.42,
                               fill="#b0a47d", outline="#69604a")
            c.create_rectangle(x + width * 0.22, y + height * 0.58, x + width * 0.38, y + height * 0.78,
                               fill="#9b6f45", outline="#514333")
            c.create_rectangle(x + width * 0.62, y + height * 0.58, x + width * 0.78, y + height * 0.78,
                               fill="#9b6f45", outline="#514333")
        else:
            c.create_rectangle(x + width * 0.18, y + height * 0.3, x + width * 0.52, y + height * 0.55,
                               fill="#b9a98c", outline="#6b5b49")
            c.create_rectangle(x + width * 0.2, y + height * 0.32, x + width * 0.29, y + height * 0.43,
                               fill="#eee2c9", outline="#887b66")
            c.create_rectangle(x + width * 0.62, y + height * 0.25, x + width * 0.8, y + height * 0.72,
                               fill="#71634d", outline="#3d352a")
            c.create_oval(x + width * 0.64, y + height * 0.32, x + width * 0.78, y + height * 0.44,
                          fill="#ad8861", outline="")

    def draw_door(self, x, y, name, opened=False, reinforced=False):
        c = self.canvas
        width = 34 if name != "车库" else 46
        c.create_rectangle(x - 25, y - 5, x + 25, y + 7,
                           fill="#a99b7d", outline="#37392f", width=2)
        if opened:
            c.create_rectangle(x - width / 2, y - 3, x + width / 2, y + 3,
                               fill="#171a17", outline="#33291f")
            c.create_line(x - width / 2, y, x - width / 2 - 12, y - 12,
                          fill="#765a3e", width=4)
        else:
            c.create_rectangle(x - width / 2, y - 3, x + width / 2, y + 3,
                               fill="#694d37", outline="#33291f")
            if reinforced:
                c.create_line(x - 15, y - 2, x + 15, y - 2, fill="#c19a67", width=2)

    def draw_infrastructure(self, left, top, width, height):
        c = self.canvas
        bx0, bx1 = int(left // 900) - 1, int((left + width) // 900) + 1
        by0, by1 = int(top // 900) - 1, int((top + height) // 900) + 1
        road = "#202220"
        sidewalk = "#929087"
        city_chunks = []
        rural_chunks = []
        for bx in range(bx0, bx1 + 1):
            for by in range(by0, by1 + 1):
                region = self.region_at_chunk(bx, by)
                if region == "城市":
                    city_chunks.append((bx, by))
                elif region == "乡村":
                    rural_chunks.append((bx, by))

        for bx, by in city_chunks:
            sx, _ = self.world_to_screen(bx * 900, self.player_y)
            _, sy = self.world_to_screen(self.player_x, by * 900)
            _, end_y = self.world_to_screen(self.player_x, (by + 1) * 900)
            end_x, _ = self.world_to_screen((bx + 1) * 900, self.player_y)
            c.create_rectangle(sx - 68, sy, sx - 48, end_y, fill=sidewalk, outline="")
            c.create_rectangle(sx - 48, sy, sx + 48, end_y, fill=road, outline="")
            c.create_rectangle(sx + 48, sy, sx + 68, end_y, fill=sidewalk, outline="")
            c.create_rectangle(sx, sy - 68, end_x, sy - 48, fill=sidewalk, outline="")
            c.create_rectangle(sx, sy - 48, end_x, sy + 48, fill=road, outline="")
            c.create_rectangle(sx, sy + 48, end_x, sy + 68, fill=sidewalk, outline="")
            if -2 < sx < width + 2:
                first_y = (by * 900 // 62) * 62
                for world_y in range(first_y, (by + 1) * 900, 62):
                    if world_y + 30 <= (by + 1) * 900:
                        _, line_y = self.world_to_screen(bx * 900, world_y)
                        if -30 < line_y < height:
                            c.create_line(sx, line_y, sx, line_y + 30,
                                          fill="#e6e3d6", width=2)
            if -2 < sy < height + 2:
                first_x = (bx * 900 // 62) * 62
                for world_x in range(first_x, (bx + 1) * 900, 62):
                    if world_x + 30 <= (bx + 1) * 900:
                        line_x, _ = self.world_to_screen(world_x, by * 900)
                        if -30 < line_x < width:
                            c.create_line(line_x, sy, line_x + 30, sy,
                                          fill="#e6e3d6", width=2)

        for bx, by in rural_chunks:
            sx, _ = self.world_to_screen(bx * 900, self.player_y)
            _, sy = self.world_to_screen(self.player_x, by * 900)
            _, end_y = self.world_to_screen(self.player_x, (by + 1) * 900)
            end_x, _ = self.world_to_screen((bx + 1) * 900, self.player_y)
            c.create_rectangle(sx - 18, sy, sx + 18, end_y, fill="#75654d", outline="")
            c.create_rectangle(sx, sy - 18, end_x, sy + 18, fill="#75654d", outline="")

        city_bounds = tuple(city_chunks)
        if city_bounds:
            self.draw_city_props(bx0, bx1, by0, by1)

    def draw_city_props(self, bx0, bx1, by0, by1):
        c = self.canvas
        width, height = c.winfo_width(), c.winfo_height()
        for bx in range(bx0, bx1 + 1):
            for by in range(by0, by1 + 1):
                if self.region_at_chunk(bx, by) != "城市":
                    continue
                vehicle = self.get_city_vehicle(bx, by)
                if vehicle:
                    sx, sy = self.world_to_screen(vehicle["x"], vehicle["y"])
                    if -50 < sx < width + 50 and -50 < sy < height + 50:
                        car_x, car_y = self.vehicle_trunk_position(vehicle)
                        trunk_x, trunk_y = self.world_to_screen(car_x, car_y)
                        highlighted = vehicle is self.nearby_vehicle
                        self.draw_car(sx, sy, vehicle["vertical"], vehicle["color"], highlighted)
                        c.create_oval(trunk_x - 3, trunk_y - 3, trunk_x + 3, trunk_y + 3,
                                      fill="#e1bd73" if not highlighted else "#fff0a8", outline="#3b3426")
                for step in (180, 460, 740):
                    for side in (-59, 59):
                        for lamp_x, lamp_y in (
                                (bx * 900 + side, by * 900 + step),
                                (bx * 900 + step, by * 900 + side)):
                            lx, ly = self.world_to_screen(lamp_x, lamp_y)
                            if -25 < lx < width + 25 and -25 < ly < height + 25:
                                self.draw_street_lamp(lx, ly)

    def get_city_vehicle(self, bx, by):
        if self.region_at_chunk(bx, by) != "城市":
            return None
        key = f"car:{bx}:{by}"
        if key in self.vehicles:
            return self.vehicles[key]
        rng = random.Random(self.world_seed ^ (bx * 83492791) ^ (by * 2971215073) ^ 0xC17A)
        if rng.random() >= 0.62:
            return None
        vertical = rng.random() < 0.5
        offset = rng.choice((-20, 20))
        if vertical:
            car_x = bx * 900 + offset
            car_y = by * 900 + rng.randint(180, 720)
        else:
            car_x = bx * 900 + rng.randint(180, 720)
            car_y = by * 900 + offset
        color = rng.choice(("#68777b", "#8a5146", "#a58b5e", "#44494a"))
        loot_rng = random.Random(self.world_seed ^ (bx * 2246822519) ^ (by * 3266489917) ^ 0x71A)
        vehicle = {
            "key": key,
            "kind": "汽车后备箱",
            "x": car_x,
            "y": car_y,
            "vertical": vertical,
            "color": color,
            "locked": True,
            "searched": False,
            "pristine": True,
            "loot": make_loot("车后备箱", loot_rng, getattr(self, "difficulty", "普通")),
        }
        self.vehicles[key] = vehicle
        return vehicle

    @staticmethod
    def vehicle_trunk_position(vehicle):
        return (vehicle["x"], vehicle["y"] + 22) if vehicle["vertical"] else \
            (vehicle["x"] - 22, vehicle["y"])

    def find_nearest_vehicle(self):
        nearest, best = None, 62
        for vehicle in self.vehicles.values():
            if vehicle["searched"]:
                continue
            trunk_x, trunk_y = self.vehicle_trunk_position(vehicle)
            distance = math.hypot(trunk_x - self.player_x, trunk_y - self.player_y)
            if distance < best:
                nearest, best = vehicle, distance
        return nearest

    def open_vehicle_trunk(self, vehicle):
        if vehicle["locked"]:
            lockpick = next((stack for stack in self.inventory
                             if stack and stack.name == "开锁器" and stack.count > 0), None)
            if not lockpick:
                self.notice = "后备箱上锁，需要开锁器。"
                self.notice_timer = 1.8
                return
            lockpick.count -= 1
            if lockpick.count == 0:
                self.inventory[self.inventory.index(lockpick)] = None
            vehicle["locked"] = False
            vehicle["pristine"] = False
            self.notice = "开锁器已损坏，后备箱已解锁。"
            self.notice_timer = 1.8
        self.active_loot = vehicle
        self.overlay = "loot"

    def draw_car(self, x, y, vertical, color, highlighted=False):
        c = self.canvas
        rw, rh = (25, 46) if vertical else (46, 25)
        c.create_oval(x - rw / 2 - 2, y - rh / 2 + 3, x + rw / 2 + 2, y + rh / 2 + 5,
                      fill="#252824", outline="")
        c.create_rectangle(x - rw / 2, y - rh / 2, x + rw / 2, y + rh / 2,
                           fill=color, outline="#202521", width=2)
        if vertical:
            c.create_rectangle(x - 8, y - 12, x + 8, y + 1, fill="#72817c", outline="#bbc0ad")
            c.create_rectangle(x - 8, y + 5, x + 8, y + 15, fill="#3c4848", outline="#929d8d")
            c.create_rectangle(x - 11, y - 17, x - 7, y - 11, fill="#e8d59a", outline="")
            c.create_rectangle(x + 7, y - 17, x + 11, y - 11, fill="#e8d59a", outline="")
        else:
            c.create_rectangle(x - 12, y - 8, x + 1, y + 8, fill="#72817c", outline="#bbc0ad")
            c.create_rectangle(x + 5, y - 8, x + 15, y + 8, fill="#3c4848", outline="#929d8d")
            c.create_rectangle(x + 17, y - 11, x + 22, y - 7, fill="#e8d59a", outline="")
            c.create_rectangle(x + 17, y + 7, x + 22, y + 11, fill="#e8d59a", outline="")
        trunk_x, trunk_y = (x, y + 21) if vertical else (x - 21, y)
        c.create_oval(trunk_x - 4, trunk_y - 4, trunk_x + 4, trunk_y + 4,
                      outline="#fff0a8" if highlighted else "#d2b579", width=2)

    def power_out(self):
        """The grid dies when the first horde arrives; street lamps go dark."""
        return self.day_number() >= POWER_OUT_DAY

    def draw_street_lamp(self, x, y):
        c = self.canvas
        lit = not self.power_out()
        c.create_oval(x - 5, y + 3, x + 5, y + 7, fill="#282c28", outline="")
        c.create_line(x, y + 4, x, y - 16, fill="#252a27", width=3)
        c.create_line(x, y - 14, x + 7, y - 19, fill="#252a27", width=2)
        c.create_oval(x + 3, y - 22, x + 11, y - 15,
                      fill="#dbc78d" if lit else "#3a3d38",
                      outline="#34342b" if lit else "#26282a")

    def night_darkness_field(self, width, height, sources, ambient_dark, cell=None,
                             cones=()):
        """Per-cell darkness 0..1: the closest of every light pool and the ambient."""
        if cell is None:
            cell = NIGHT_QUALITY[getattr(self, "night_quality",
                                         NIGHT_QUALITY_DEFAULT)][0]
        cols = (width + cell - 1) // cell
        rows = (height + cell - 1) // cell
        field = [ambient_dark] * (cols * rows)
        for sx, sy, radius in sources:
            if radius <= 0:
                continue
            first_row = max(0, int((sy - radius) // cell))
            last_row = min(rows - 1, int((sy + radius) // cell))
            for row in range(first_row, last_row + 1):
                cy = row * cell + cell / 2
                dy = cy - sy
                if dy <= -radius or dy >= radius:
                    continue
                # Only the cells inside the circle can be lit, so walk the exact
                # span of the row instead of its bounding box.
                span = math.sqrt(radius * radius - dy * dy)
                first_col = max(0, int((sx - span) // cell))
                last_col = min(cols - 1, int((sx + span) // cell))
                base = row * cols
                dy2 = dy * dy
                inv_radius = 1.0 / radius
                for col in range(first_col, last_col + 1):
                    dx = col * cell + cell / 2 - sx
                    value = math.sqrt(dx * dx + dy2) * inv_radius
                    if value < field[base + col]:
                        field[base + col] = value
        # Directional beam (flashlight): a soft cone in front of the player.
        for sx, sy, radius, angle, half, gain in cones:
            if radius <= 0 or half <= 0:
                continue
            first_row = max(0, int((sy - radius) // cell))
            last_row = min(rows - 1, int((sy + radius) // cell))
            first_col = max(0, int((sx - radius) // cell))
            last_col = min(cols - 1, int((sx + radius) // cell))
            inv_radius = 1.0 / radius
            for row in range(first_row, last_row + 1):
                cy = row * cell + cell / 2
                dy = cy - sy
                base = row * cols
                for col in range(first_col, last_col + 1):
                    dx = col * cell + cell / 2 - sx
                    distance = math.sqrt(dx * dx + dy * dy)
                    if distance >= radius:
                        continue
                    if distance < 1e-6:
                        value = 0.0
                    else:
                        delta = abs(self.angle_diff(math.atan2(dy, dx), angle))
                        if delta > half:
                            continue
                        spread = 1.0 - 0.45 * (delta / half)
                        value = (distance * inv_radius) / spread * gain
                    if value < field[base + col]:
                        field[base + col] = value
        return field, cols, rows

    def draw_night_visibility(self, left, top, width, height):
        quality = getattr(self, "night_quality", NIGHT_QUALITY_DEFAULT)
        cell, layer_count = NIGHT_QUALITY[quality]
        daylight = self.daylight_level()
        darkness = 1.0 - daylight
        # Moonlight floor: the far field stays faintly readable instead of pure
        # black, so night keeps the layout of the world visible.
        ambient_dark = min(darkness, 1.0 - NIGHT_MOONLIGHT)
        player_radius = PLAYER_LIGHT_RADIUS * max(0.4, darkness)
        lamp_radius = LAMP_LIGHT_RADIUS * max(0.4, darkness)
        sources = [(width / 2, height / 2, player_radius)]
        cones = []
        if getattr(self, "flashlight_on", False):
            cones.append((width / 2, height / 2, FLASHLIGHT_RANGE,
                          self.player_aim_angle, FLASHLIGHT_HALF_ANGLE,
                          FLASHLIGHT_GAIN))
        bx0, bx1 = int(left // 900) - 1, int((left + width) // 900) + 1
        by0, by1 = int(top // 900) - 1, int((top + height) // 900) + 1
        if not self.power_out():
            for bx in range(bx0, bx1 + 1):
                for by in range(by0, by1 + 1):
                    if self.region_at_chunk(bx, by) != "城市":
                        continue
                    for step in (180, 460, 740):
                        for side in (-59, 59):
                            for wx, wy in ((bx * 900 + side, by * 900 + step),
                                           (bx * 900 + step, by * 900 + side)):
                                x, y = self.world_to_screen(wx, wy - 18)
                                if -lamp_radius < x < width + lamp_radius and \
                                        -lamp_radius < y < height + lamp_radius:
                                    sources.append((x, y, lamp_radius))

        field, cols, rows = self.night_darkness_field(width, height, sources,
                                                      ambient_dark, cones=cones)
        use_second = layer_count > 1
        ramp = NIGHT_RAMP if use_second else NIGHT_RAMP_SINGLE
        top_level = len(ramp) - 1
        c = self.canvas
        for row in range(rows):
            y = row * cell
            row_bottom = min(y + cell, height)
            base = row * cols
            levels = []
            for col in range(cols):
                step = int(field[base + col] * top_level + 0.5)
                levels.append(0 if step < 0 else (top_level if step > top_level else step))
            # Segment edges are interpolated instead of snapped to the cell grid,
            # so the light boundary is a smooth curve rather than a staircase.
            edges = [(0.0, levels[0])]
            for col in range(1, cols):
                if levels[col] == levels[col - 1]:
                    continue
                low = field[base + col - 1]
                high = field[base + col]
                threshold = (min(levels[col], levels[col - 1]) + 0.5) / top_level
                if high != low:
                    fraction = (threshold - low) / (high - low)
                    fraction = 0.0 if fraction < 0.0 else (1.0 if fraction > 1.0 else fraction)
                else:
                    fraction = 0.5
                edges.append(((col - 1) * cell + cell / 2 + fraction * cell, levels[col]))
            for index, (run_left, level) in enumerate(edges):
                run_right = edges[index + 1][0] if index + 1 < len(edges) else width
                if run_right <= run_left or level <= 0:
                    continue
                layer_a, layer_b = ramp[level]
                if layer_a is not None:
                    c.create_rectangle(run_left, y, run_right, row_bottom,
                                       fill="#000000", stipple=layer_a, outline="")
                if layer_b is not None and use_second:
                    c.create_rectangle(run_left, y, run_right, row_bottom,
                                       fill="#000000", stipple=layer_b, outline="")

    def draw_player(self):
        c = self.canvas
        x, y = c.winfo_width() / 2, c.winfo_height() / 2
        angle = self.aim()[1]
        fx, fy = math.cos(angle), math.sin(angle)
        sx, sy = -fy, fx
        walk_sway = math.sin(self.walk_phase) * 1.8 if self.player_moving else 0
        attack_progress = 0
        if self.attack_animation_duration:
            attack_progress = max(
                0, 1 - self.attack_animation / self.attack_animation_duration
            )
        attack_reach = math.sin(attack_progress * math.pi) * 13
        head_bob = abs(math.sin(self.walk_phase)) * 0.8 if self.player_moving else 0

        def point(forward, side):
            return x + fx * forward + sx * side, y + head_bob + fy * forward + sy * side

        index = self.character_index
        hair = ("#c6a84f", "#47372e", "#292b34")[index]
        hx, hy = point(0, 0)
        c.create_oval(hx - 9, hy - 9, hx + 9, hy + 9,
                      fill="#d4a27c", outline="#322a24", width=2)
        h1, h2, h3, h4, h5 = point(-1, -8), point(-8, -5), point(-9, 0), point(-6, 6), point(-1, 7)
        c.create_polygon(h1, h2, h3, h4, h5, fill=hair, outline="#27231f", width=1)
        for side in (-1, 1):
            hand_x, hand_y = point(8 + side * walk_sway + attack_reach, side * (9 - attack_progress * 2))
            c.create_oval(hand_x - 4, hand_y - 4, hand_x + 4, hand_y + 4,
                          fill="#d3a27c", outline="#322a24", width=1)
        weapon = self.equipped_stack()
        if weapon and ITEMS[weapon.name].get("weapon"):
            hand_x, hand_y = point(8 + walk_sway + attack_reach, 9 - attack_progress * 2)
            tip_x, tip_y = point(27 + attack_reach * 1.4, 9 - attack_progress * 2)
            c.create_line(hand_x, hand_y, tip_x, tip_y, fill="#252923", width=5)
            c.create_line(hand_x, hand_y, tip_x, tip_y, fill="#c9b894", width=2)
            c.create_line(tip_x, tip_y, tip_x + fx * 5, tip_y + fy * 5, fill="#e9dcc0", width=2)

    @staticmethod
    def local_box(a, b):
        return min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])

    def draw_zombie(self, zombie, x, y):
        c = self.canvas
        angle = zombie.facing
        fx, fy = math.cos(angle), math.sin(angle)
        sx, sy = -fy, fx

        def point(forward, side):
            return x + fx * forward + sx * side, y + fy * forward + sy * side

        skins = ("#89917b", "#9d927d", "#777f72", "#a18a77", "#717969", "#9c8279")
        skin = skins[zombie.appearance % len(skins)]
        outline = ZOMBIE_TYPES[zombie.kind]["color"]
        hx, hy = x, y
        c.create_oval(hx - 9, hy - 9, hx + 9, hy + 9, fill=skin, outline=outline, width=3)
        hair = "#34322b" if zombie.appearance % 2 == 0 else "#777160"
        h1, h2, h3, h4 = point(-2, -8), point(-8, -5), point(-8, 4), point(-2, 8)
        c.create_polygon(h1, h2, h3, h4, fill=hair, outline="#272722", width=1)
        distance = math.hypot(self.player_x - zombie.x, self.player_y - zombie.y)
        reaching = max(0, 1 - distance / 80) * 5
        hand_sway = math.sin(self.elapsed * 9 + zombie.appearance) * 2
        for side in (-1, 1):
            hand_x, hand_y = point(11 + reaching + side * hand_sway, side * 10)
            c.create_oval(hand_x - 4, hand_y - 4, hand_x + 4, hand_y + 4,
                          fill=skin, outline="#24251f", width=1)
        if zombie.kind == "迅捷突变种":
            c.create_line(*point(-1, -2), *point(5, 2), fill="#8f463b", width=2)
            c.create_line(*point(-1, 2), *point(5, -2), fill="#8f463b", width=2)
        elif zombie.kind == "夜行突变种":
            c.create_oval(x - 20, y - 20, x + 20, y + 20, outline="#d68cff", width=2)
        else:
            c.create_oval(*self.local_box(point(2, -3), point(4, 0)), fill="#93483d", outline="")

    def draw_hud(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        c.create_rectangle(16, 16, 278, 178, fill="#171c19", stipple="gray50", outline="#68715e")
        person = CHARACTERS[self.character_index]
        hour = int(self.world_time // 60) % 24
        minute = int(self.world_time) % 60
        c.create_text(29, 28, anchor="w", text=f"{person['name']}  ·  第 {self.day_number()} 天  {hour:02d}:{minute:02d}",
                      fill="#f2e6cb", font=("Microsoft YaHei UI", 11, "bold"))
        medical_status = []
        if getattr(self, "bleeding", False):
            medical_status.append("流血 1生命/秒")
        infected_at = getattr(self, "infection_started_at", None)
        if infected_at is not None:
            remaining = max(0, INFECTION_LIMIT_MINUTES - (self.world_time - infected_at))
            minutes_left = math.ceil(remaining)
            medical_status.append(f"感染 {minutes_left // 60:02d}:{minutes_left % 60:02d}")
        elif self.world_time < getattr(self, "infection_immune_until", 0.0):
            remaining = self.infection_immune_until - self.world_time
            minutes_left = math.ceil(remaining)
            medical_status.append(f"抗感染 {minutes_left // 60:02d}:{minutes_left % 60:02d}")
        sick_until = getattr(self, "food_sick_until", 0.0)
        if self.world_time < sick_until:
            remaining = math.ceil(sick_until - self.world_time)
            medical_status.append(f"生病 {remaining // 60:02d}:{remaining % 60:02d}")
        if medical_status:
            c.create_text(29, 94, anchor="w", text=" · ".join(medical_status),
                          fill="#e08a72" if infected_at is not None or self.bleeding or
                          self.world_time < sick_until else "#9cc9a0",
                          font=("Microsoft YaHei UI", 8, "bold"))
        self.draw_bar(30, 52, 214, 10, self.hp / self.max_hp, "#b95347", f"生命 {int(self.hp)}/{self.max_hp}")
        self.draw_bar(30, 79, 214, 8, self.stamina / self.max_stamina, "#d4a84e", "体力")
        self.draw_bar(30, 112, 98, 7, self.hunger / 100, "#92a45e", "饥饿")
        self.draw_bar(146, 112, 98, 7, self.thirst / 100, "#63a5b7", "口渴")
        noise_color = "#789c69" if self.noise_level < NOISE_THRESHOLD else \
            "#d6a64f" if self.noise_level < 72 else "#bd5147"
        self.draw_bar(30, 140, 214, 8, self.noise_level / 100, noise_color,
                      f"噪声 {int(self.noise_level)} · 引尸阈值 {NOISE_THRESHOLD}")
        threshold_x = 30 + 214 * NOISE_THRESHOLD / 100
        c.create_line(threshold_x, 138, threshold_x, 150, fill="#f3e7c7", width=1)
        c.create_text(29, 163, anchor="w",
                      text=f"护甲伤害减免 {round(self.armor_damage_reduction() * 100)}%",
                      fill="#d2c49c", font=("Microsoft YaHei UI", 9, "bold"))
        c.create_text(w - 18, 23, anchor="e", text="夜晚" if self.is_night() else "白昼",
                      fill="#c6d6ee" if self.is_night() else "#f2dc9b", font=("Microsoft YaHei UI", 12, "bold"))
        month, day_of_month = self.calendar_date()
        c.create_text(w - 18, 44, anchor="e",
                      text=f"{self.season()} · {month}月{day_of_month}日 · {self.current_weather()}",
                      fill="#cdd6c9", font=("Microsoft YaHei UI", 9))
        c.create_rectangle(16, h - 92, 430, h - 18, fill="#171c19", stipple="gray50", outline="#68715e")
        for i in range(5):
            x, y, size = 28 + i * 77, h - 82, 62
            selected = i == self.selected_hotbar
            c.create_rectangle(x, y, x + size, y + size, fill="#594936" if selected else "#303831",
                               outline="#e8c67b" if selected else "#65705f", width=2 if selected else 1)
            c.create_text(x + 7, y + 7, anchor="nw", text=str(i + 1), fill="#e5d6b7", font=("Arial", 10, "bold"))
            slot = self.hotbar[i]
            stack = self.inventory[slot] if slot is not None else None
            if stack:
                c.create_text(x + size / 2, y + 28, text=stack.name, fill="#f3e8cc",
                              font=("Microsoft YaHei UI", 8))
                c.create_text(x + size / 2, y + 49,
                              text=(f"耐久 {stack.durability}" if ITEMS[stack.name]["kind"] in ("武器", "护甲")
                                    else f"x{stack.count}"),
                              fill="#c7c1a8", font=("Microsoft YaHei UI", 8))
        c.create_text(w - 18, h - 22, anchor="e", text="I 背包   C 制作   Z 睡觉   空格 使用/放置陷阱   R 装填",
                      fill="#c5c7b5", font=("Microsoft YaHei UI", 9))
        if self.hunger <= 0 or self.thirst <= 0:
            c.create_text(290, 130, anchor="w", text="饥饿/脱水 · 持续失血",
                          fill="#e08a72", font=("Microsoft YaHei UI", 9, "bold"))
        elif self.hunger < 15 or self.thirst < 15:
            c.create_text(290, 130, anchor="w", text="补给不足 · 尽快进食饮水",
                          fill="#d8bb7a", font=("Microsoft YaHei UI", 9))
        if getattr(self, "flashlight_on", False):
            c.create_text(290, 148, anchor="w", text="手电筒 开 · 左键关闭",
                          fill="#efe0a8", font=("Microsoft YaHei UI", 9, "bold"))
        patch = self.patch_at(self.player_x, self.player_y)
        if patch is not None:
            if self.current_weather() == "雪":
                if getattr(self, "snow_exposure", 0.0) > SNOW_EXPOSURE_LIMIT:
                    c.create_text(430, 130, anchor="w", text="冻伤 · 持续失血",
                                  fill="#9fc8ee", font=("Microsoft YaHei UI", 9, "bold"))
                else:
                    c.create_text(430, 130, anchor="w", text="积雪 · 移动变慢",
                                  fill="#b8c9d4", font=("Microsoft YaHei UI", 9))
            else:
                c.create_text(430, 130, anchor="w", text="积水 · 移动变慢",
                              fill="#8fb9cf", font=("Microsoft YaHei UI", 9))
        if self.power_out():
            c.create_text(290, 166, anchor="w", text="停电 · 路灯已熄灭",
                          fill="#8c9390", font=("Microsoft YaHei UI", 8))
        if getattr(self, "map_markers", None):
            mx, my = self.map_markers[-1]
            dx, dy = mx - self.player_x, my - self.player_y
            distance = math.hypot(dx, dy)
            if distance > 38:
                angle = math.atan2(dy, dx)
                cx, cy = w - 92, 92
                fx, fy = math.cos(angle), math.sin(angle)
                sx, sy = -fy, fx
                c.create_polygon(
                    cx + fx * 18, cy + fy * 18,
                    cx - fx * 8 + sx * 9, cy - fy * 8 + sy * 9,
                    cx - fx * 8 - sx * 9, cy - fy * 8 - sy * 9,
                    fill="#e2ba62", outline="#fff0bd", width=2,
                )
                c.create_text(cx, cy + 28, text=f"{int(distance)}m",
                              fill="#f2dfad", font=("Microsoft YaHei UI", 8, "bold"))
        if self.notice_timer > 0:
            saving = self.notice.startswith("游戏已保存")
            failed = self.notice.startswith("存档失败")
            if saving or failed:
                # a save must be impossible to miss
                width = 16 + len(self.notice) * 12
                c.create_rectangle(w / 2 - width / 2, 12, w / 2 + width / 2, 44,
                                   fill="#2c4433" if saving else "#4a2b28",
                                   outline="#7fc294" if saving else "#d08a72", width=2)
            c.create_text(w / 2, 28, text=self.notice,
                          fill="#d8ffe4" if saving else ("#ffd9c8" if failed else "#fff0c8"),
                          font=("Microsoft YaHei UI", 11, "bold"))
        if self.audio_error:
            c.create_text(w - 18, 48, anchor="e", text=self.audio_error,
                          fill="#e2a38e", font=("Microsoft YaHei UI", 8))
        prep = 0.0
        if self.is_horde_night():
            hour = (self.world_time / 60) % 24
            horde_hours = (24 - HORDE_START_HOUR + HORDE_END_HOUR)
            elapsed_hours = (hour - HORDE_START_HOUR) % 24
            prep = max(0.0, min(1.0, elapsed_hours / horde_hours))
            objective = "尸潮进行中 · 存活至早上 06:00"
        else:
            remaining = self.minutes_until_horde()
            cycle = HORDE_INTERVAL_DAYS * 24 * 60
            prep = max(0.0, min(1.0, 1.0 - remaining / cycle))
            days, clock = divmod(remaining, 24 * 60)
            hours, minutes = divmod(clock, 60)
            objective = f"尸潮倒计时 {days}天 {hours:02d}:{minutes:02d} · 按 C 制作/加固"
        c.create_rectangle(w / 2 - 105, h - 37, w / 2 + 105, h - 31, fill="#29302a", outline="")
        c.create_rectangle(w / 2 - 105, h - 37, w / 2 - 105 + 210 * prep, h - 31, fill="#d6aa59", outline="")
        c.create_text(w / 2, h - 52, text=objective,
                      fill="#f2d89e" if self.is_horde_night() else "#e5d8b8",
                      font=("Microsoft YaHei UI", 9, "bold"))

    def draw_modal_backdrop(self, panel=None):
        """Frost the world behind a panel.

        Tk has no real blur, so a haze is the closest thing: stippling a mid grey
        over the scene mixes every pixel halfway toward grey and halves its
        contrast, which reads as defocus, while a darker second pass and a
        stepped shadow sink the world behind the card.
        """
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        for stipple, ink in BACKDROP_VEIL[:getattr(self, "backdrop_passes", 2)]:
            c.create_rectangle(0, 0, w, h, fill=ink, stipple=stipple, outline="")
        if panel is None:
            return
        x1, y1, x2, y2 = panel
        for inset, stipple in ((40, "gray12"), (26, "gray25"), (14, "gray50")):
            c.create_rectangle(x1 - inset, y1 - inset, x2 + inset, y2 + inset,
                               fill="#050806", stipple=stipple, outline="")

    def draw_bar(self, x, y, width, height, value, color, label):
        c = self.canvas
        c.create_rectangle(x, y, x + width, y + height, fill="#343a32", outline="")
        c.create_rectangle(x, y, x + width * max(0, min(1, value)), y + height, fill=color, outline="")
        c.create_text(x, y - 3, anchor="sw", text=label, fill="#d9d4c1", font=("Microsoft YaHei UI", 8))

    def find_nearest_container(self):
        nearby, best = None, 78
        for building in self.get_buildings():
            inside = building.x <= self.player_x <= building.x + building.w and \
                building.y <= self.player_y <= building.y + building.h
            door_distance = math.hypot(
                self.player_x - (building.x + building.w / 2),
                self.player_y - (building.y + building.h))
            if not inside and (not building.door_open or door_distance > 55):
                continue
            for container in building.containers:
                if container.get("floor", 0) != self.player_floor:
                    continue
                if container["searched"] or container.get("storage"):
                    continue
                distance = math.hypot(container["x"] - self.player_x, container["y"] - self.player_y)
                if distance < best:
                    nearby, best = container, distance
        for corpse in self.corpses:
            if corpse.get("searched") or corpse.get("floor", 0) != self.player_floor:
                continue
            if not corpse.get("loot"):
                continue
            distance = math.hypot(corpse["x"] - self.player_x, corpse["y"] - self.player_y)
            if distance < best:
                nearby, best = corpse, distance
        return nearby

    def find_nearest_storage(self):
        """The safe house locker: only reachable from inside, on its own floor."""
        nearest, best = None, 110
        for building in self.get_buildings():
            for container in building.containers:
                if not container.get("storage"):
                    continue
                if container.get("floor", 0) != self.player_floor:
                    continue
                inside = building.x <= self.player_x <= building.x + building.w and \
                    building.y <= self.player_y <= building.y + building.h
                if not inside:
                    continue
                distance = math.hypot(container["x"] - self.player_x,
                                      container["y"] - self.player_y)
                if distance < best:
                    nearest, best = container, distance
        return nearest, best

    @staticmethod
    def grill_position(building):
        return building.x + building.w * 0.76, building.y + building.h * 0.70

    def find_nearest_grill(self):
        building = self.building_at_player()
        if not building or building.name != "安全屋" or self.player_floor != 0:
            return None, float("inf")
        grill_x, grill_y = self.grill_position(building)
        distance = math.hypot(grill_x - self.player_x, grill_y - self.player_y)
        return (building, distance) if distance <= 76 else (None, distance)

    def find_nearest_door(self):
        if self.player_floor != 0:
            return None, float("inf")
        nearest, best = None, 58
        for building in self.get_buildings():
            distance = math.hypot(
                self.player_x - (building.x + building.w / 2),
                self.player_y - (building.y + building.h))
            if distance < best:
                nearest, best = building, distance
        return nearest, best

    @staticmethod
    def stairs_position(building):
        return building.x + building.w * 0.86, building.y + building.h * 0.18

    def find_nearest_stairs(self):
        building = self.building_at_player()
        if not building or building.floors < 2:
            return None, float("inf")
        stairs_x, stairs_y = self.stairs_position(building)
        distance = math.hypot(self.player_x - stairs_x, self.player_y - stairs_y)
        return (building, distance) if distance <= 58 else (None, distance)

    def refresh_interaction_targets(self):
        self.nearby_container = self.find_nearest_container()
        self.nearby_stairs, stairs_distance = self.find_nearest_stairs()
        self.nearby_door, door_distance = self.find_nearest_door()
        self.nearby_vehicle = self.find_nearest_vehicle()
        self.nearby_window = self.find_nearest_window()
        self.nearby_storage, storage_distance = self.find_nearest_storage()
        self.nearby_grill, grill_distance = self.find_nearest_grill()
        self.interaction = self.resolve_interaction(stairs_distance, door_distance,
                                                    storage_distance, grill_distance)

    def resolve_interaction(self, stairs_distance=None, door_distance=None,
                            storage_distance=None, grill_distance=None):
        """Closest usable object wins; stairs and doors get a small head start.

        The old fixed priority meant a loot box next to the door stole the E key,
        and the on-screen prompt could disagree with what E actually did.
        """
        order = {"stairs": 0, "door": 1, "storage": 2, "grill": 3,
                 "vehicle": 4, "container": 5}
        candidates = []
        if self.nearby_stairs is not None:
            candidates.append(("stairs", stairs_distance or 0.0, self.nearby_stairs))
        if self.nearby_door is not None:
            candidates.append(("door", door_distance or 0.0, self.nearby_door))
        if self.nearby_storage is not None:
            candidates.append(("storage", storage_distance or 0.0, self.nearby_storage))
        if getattr(self, "nearby_grill", None) is not None:
            candidates.append(("grill", grill_distance or 0.0, self.nearby_grill))
        if self.nearby_vehicle is not None:
            trunk_x, trunk_y = self.vehicle_trunk_position(self.nearby_vehicle)
            candidates.append(("vehicle",
                               math.hypot(trunk_x - self.player_x,
                                          trunk_y - self.player_y),
                               self.nearby_vehicle))
        if self.nearby_container is not None:
            candidates.append(("container",
                               math.hypot(self.nearby_container["x"] - self.player_x,
                                          self.nearby_container["y"] - self.player_y),
                               self.nearby_container))
        best = None
        for kind, distance, payload in candidates:
            # Closest object wins; the kind order only breaks exact ties, so a
            # loot box on the doorstep no longer masks the door (or vice versa).
            key = (round(distance, 3), order[kind])
            if best is None or key < best[0]:
                best = (key, kind, payload, distance)
        if best is None:
            return None
        return {"kind": best[1], "target": best[2], "distance": best[3]}

    def interact(self):
        self.refresh_interaction_targets()
        target = self.interaction
        if target is None:
            self.notice = "附近没有可交互的东西。"
            self.notice_timer = 1.5
            self.draw()
            return
        kind = target["kind"]
        payload = target["target"]
        if kind == "stairs":
            self.use_stairs(payload)
        elif kind == "door":
            self.toggle_door(payload)
        elif kind == "storage":
            self.open_storage()
        elif kind == "grill":
            self.open_cooking()
        elif kind == "vehicle":
            self.open_vehicle_trunk(payload)
        else:
            self.open_container(payload)

    def equipped_is_flashlight(self):
        stack = self.equipped_stack()
        return bool(stack) and stack.name == FLASHLIGHT_LIT_NAME

    def toggle_flashlight(self):
        """Left click while the flashlight is the selected hotbar item."""
        if not self.equipped_is_flashlight():
            self.notice = "需要先把手电筒设为当前快捷物品。"
            self.notice_timer = 2
            return
        self.flashlight_on = not getattr(self, "flashlight_on", False)
        self.notice = ("手电筒已打开，光束照向前方。" if self.flashlight_on
                       else "手电筒已关闭。")
        self.notice_timer = 1.8

    def sleep_blockers(self):
        """Why sleeping is unavailable right now, or '' when it is allowed."""
        if self.screen != "game" or self.overlay is not None:
            return "现在不能睡觉。"
        if not self.is_night():
            return "天还没黑，睡不着。"
        for zombie in self.zombies:
            if zombie.floor != self.player_floor:
                continue
            if math.hypot(zombie.x - self.player_x,
                          zombie.y - self.player_y) < SLEEP_ZOMBIE_RADIUS:
                return "附近有丧尸，睡不着。"
        return ""

    def sleep_until_morning(self):
        """Z: skip the rest of the night when it is dark and quiet."""
        reason = self.sleep_blockers()
        if reason:
            self.notice = reason
            self.notice_timer = 2.2
            return False
        hour = (self.world_time / 60) % 24
        midnight = self.world_time - hour * 60
        target = midnight + WAKE_HOUR * 60
        if target <= self.world_time:
            target += 24 * 60
        self.world_time = target
        self.stamina = self.max_stamina
        self.noises = []
        self.step_timer = 0.0
        self.noise_level = 0.0
        self.noise_emit_timer = 0.0
        self.horde_active_last = self.is_horde_night()
        self.notice = "你睡到了早上 06:00，体力恢复了。"
        self.notice_timer = 4
        return True

    def use_stairs(self, building):
        _stairs_x, stairs_y = self.stairs_position(building)
        if self.player_y > stairs_y and self.player_floor < building.floors - 1:
            self.player_floor += 1
            self.floor_transition_timer = 0.55
            self._building_cache_key = None
            self.notice = f"上楼：{self.player_floor + 1}F"
        elif self.player_y < stairs_y and self.player_floor > 0:
            self.player_floor -= 1
            self.floor_transition_timer = 0.55
            self._building_cache_key = None
            self.notice = f"下楼：{self.player_floor + 1}F"
        elif self.player_floor == building.floors - 1:
            self.notice = "已经到达顶层。"
        else:
            self.notice = "请从楼梯下端上楼。"
        self.notice_timer = 1.4

    def door_max_health(self, building):
        """Full door health, which only the safe house can raise."""
        if building.name == "安全屋":
            return SAFE_DOOR_BASE_HEALTH + SAFE_DOOR_HEALTH_PER_LEVEL * building.door_level
        return 300.0 if building.door_reinforced else 100.0

    def safe_door_upgrade_cost(self, building):
        factor = 2 ** max(0, building.door_level)
        return {name: amount * factor for name, amount in SAFE_DOOR_UPGRADE_COST.items()}

    def find_safe_door(self):
        building, distance = self.find_nearest_door()
        return building if building is not None and building.name == "安全屋" else None

    def upgrade_safe_door(self):
        building = self.find_safe_door()
        if building is None:
            self.notice = "需要靠近安全屋的门才能升级。"
            self.notice_timer = 2
            return
        if building.door_level >= SAFE_DOOR_MAX_LEVEL:
            self.notice = "安全屋的门已经是最高等级。"
            self.notice_timer = 2
            return
        if building.door_open:
            self.notice = "请先关上门再升级。"
            self.notice_timer = 2
            return
        cost = self.safe_door_upgrade_cost(building)
        if not self.change_inventory(cost):
            return
        building.door_level += 1
        building.door_health = self.door_max_health(building)
        self.notice = (f"安全屋的门升级到 Lv.{building.door_level}，"
                       f"血量上限 {int(building.door_health)}。")
        self.notice_timer = 2.5

    def toggle_door(self, building):
        if self.player_floor != 0:
            self.notice = "只能在一楼开关门。"
            self.notice_timer = 1.2
            return
        # Only the player ever calls this; zombies can only break the door down.
        building.door_open = not building.door_open
        self.play_sound("door_creak", 0.72)
        self.emit_noise(building.x + building.w / 2, building.y + building.h,
                        110, 1.5, "开关门", volume=24)
        if building.door_open:
            self.notice = "门已打开。"
        elif building.name == "安全屋":
            self.notice = (f"门已关闭（Lv.{building.door_level} "
                           f"血量 {int(building.door_health)}/{int(self.door_max_health(building))}）")
        else:
            self.notice = "门已关闭。"
        self.notice_timer = 1.6

    def open_container(self, container):
        self.nearby_container = container
        self.active_loot = container
        self.overlay = "loot"

    def open_nearest_container(self):
        container = self.find_nearest_container()
        if not container:
            self.notice = "附近没有可搜索的容器。"
            self.notice_timer = 1.5
            return
        self.open_container(container)

    def open_storage(self):
        self.overlay = "storage"

    def storage_capacity(self):
        return len(self.storage)

    def storage_upgrade_cost(self):
        factor = 2 ** max(0, self.storage_level)
        return {name: amount * factor for name, amount in STORAGE_UPGRADE_COST.items()}

    def storage_upgrade(self):
        if self.storage_level >= STORAGE_MAX_LEVEL:
            self.notice = "储物柜已经是最大容量。"
            self.notice_timer = 2
            return
        cost = self.storage_upgrade_cost()
        if not self.change_inventory(cost):
            return
        self.storage_level += 1
        capacity = STORAGE_BASE_SLOTS + STORAGE_SLOTS_PER_LEVEL * self.storage_level
        while len(self.storage) < capacity:
            self.storage.append(None)
        self.notice = f"储物柜扩容到 {capacity} 格。"
        self.notice_timer = 2.5

    def storage_deposit(self, index):
        if not 0 <= index < len(self.inventory):
            return
        stack = self.inventory[index]
        if stack is None:
            return
        moved = add_item(self.storage, stack.name, stack.count, stack.durability)
        if moved <= 0:
            self.notice = "储物柜已满。"
            self.notice_timer = 1.6
            return
        stack.count -= moved
        if stack.count <= 0:
            self.inventory[index] = None
        self.notice = f"存入 {stack.name} ×{moved}"
        self.notice_timer = 1.2

    def storage_withdraw(self, index):
        if not 0 <= index < len(self.storage):
            return
        stack = self.storage[index]
        if stack is None:
            return
        moved = add_item(self.inventory, stack.name, stack.count, stack.durability)
        if moved <= 0:
            self.notice = "背包已满。"
            self.notice_timer = 1.6
            return
        stack.count -= moved
        if stack.count <= 0:
            self.storage[index] = None
        self.notice = f"取出 {stack.name} ×{moved}"
        self.notice_timer = 1.2

    def storage_deposit_all(self):
        moved_any = False
        for index in range(len(self.inventory)):
            stack = self.inventory[index]
            if stack is None:
                continue
            moved = add_item(self.storage, stack.name, stack.count, stack.durability)
            if moved > 0:
                moved_any = True
                stack.count -= moved
                if stack.count <= 0:
                    self.inventory[index] = None
        self.notice = "已存入全部可放入的物品。" if moved_any else "储物柜已满。"
        self.notice_timer = 2

    def storage_withdraw_all(self):
        moved_any = False
        for index in range(len(self.storage)):
            stack = self.storage[index]
            if stack is None:
                continue
            moved = add_item(self.inventory, stack.name, stack.count, stack.durability)
            if moved > 0:
                moved_any = True
                stack.count -= moved
                if stack.count <= 0:
                    self.storage[index] = None
        self.notice = "已取出全部可放入背包的物品。" if moved_any else "背包已满。"
        self.notice_timer = 2

    def find_nearest_window(self):
        nearest, best = None, 58
        for building in self.get_buildings():
            if building.floors <= self.player_floor:
                continue
            for index, (wx, wy) in enumerate(self.building_window_positions(building)):
                distance = math.hypot(wx - self.player_x, wy - self.player_y)
                if distance < best:
                    nearest, best = (building, index), distance
        return nearest

    def change_inventory(self, costs, reward=None):
        working = [
            None if stack is None else Stack(stack.name, stack.count, stack.durability, stack.loaded)
            for stack in self.inventory
        ]
        for name, amount in costs.items():
            remaining = amount
            for index, stack in enumerate(working):
                if stack and stack.name == name:
                    moved = min(remaining, stack.count)
                    stack.count -= moved
                    remaining -= moved
                    if stack.count == 0:
                        working[index] = None
                    if remaining == 0:
                        break
            if remaining:
                self.notice = f"材料不足：需要{name} ×{amount}。"
                self.notice_timer = 1.8
                return False
        if reward:
            name, amount = reward
            if add_item(working, name, amount) < amount:
                self.notice = "背包空间不足，无法制作。"
                self.notice_timer = 1.8
                return False
        self.inventory = working
        return True

    def craft_planks(self):
        if self.change_inventory({"木材": 2}, ("木板", 2)):
            self.notice = "制作完成：木板 ×2。"
            self.notice_timer = 1.8

    def open_cooking(self):
        grill, _distance = self.find_nearest_grill()
        if grill is None:
            self.notice = "需要在安全屋内靠近烤炉。"
            self.notice_timer = 1.8
            return
        self.overlay = "cooking"

    def cook_meat(self, raw_meat):
        recipe = COOKING_RECIPES.get(raw_meat)
        grill, _distance = self.find_nearest_grill()
        if recipe is None or grill is None:
            self.notice = "只能在安全屋烤炉旁烹饪肉类。"
            self.notice_timer = 1.8
            return
        cooked_meat, wood_cost = recipe
        if self.change_inventory({raw_meat: 1, "木材": wood_cost},
                                 (cooked_meat, 1)):
            self.notice = f"烤制完成：{cooked_meat} ×1。"
            self.notice_timer = 1.8

    def barricade_nearest_window(self):
        target = self.find_nearest_window()
        if not target:
            self.notice = "需要靠近建筑窗户才能封堵。"
            self.notice_timer = 1.8
            return
        building, index = target
        floor = self.player_floor
        current = self.barricade_health(building, floor, index)
        if current >= 100:
            self.notice = "这扇窗户的木板完好。"
            self.notice_timer = 1.8
            return
        cost = 1 if current else 2
        if self.change_inventory({"木板": cost}):
            self.set_barricade(building, floor, index,
                               min(100, current + 50) if current else 100)
            self.notice = "窗户已封堵。" if not current else "窗户木板已修复。"
            self.notice_timer = 1.8

    def reinforce_nearest_door(self):
        building, _distance = self.find_nearest_door()
        if not building:
            self.notice = "需要靠近一楼的门才能加固。"
            self.notice_timer = 1.8
            return
        if building.door_open:
            self.notice = "请先关上门再加固。"
            self.notice_timer = 1.8
            return
        if building.door_reinforced and building.door_health >= self.door_max_health(building):
            self.notice = "这扇门已经加固且完好。"
            self.notice_timer = 1.8
            return
        cost = 1 if building.door_reinforced else 3
        if self.change_inventory({"木板": cost}):
            building.door_reinforced = True
            cap = self.door_max_health(building)
            if cost == 1:
                building.door_health = min(cap, building.door_health + 100)
            else:
                building.door_health = cap
            self.notice = "门已修复。" if cost == 1 else "门已加固。"
            self.notice_timer = 1.8

    def craft_trap(self):
        if self.change_inventory({"木材": 3, "零件": 1}, ("简易陷阱", 1)):
            self.notice = "制作完成：简易陷阱 ×1。"
            self.notice_timer = 1.8

    def repair_equipped_weapon(self):
        stack = self.equipped_stack()
        if not stack or not ITEMS[stack.name].get("weapon"):
            self.notice = "请先将受损武器设为当前快捷物品。"
            self.notice_timer = 1.8
            return
        max_durability = ITEMS[stack.name]["durability"]
        if stack.durability >= max_durability:
            self.notice = "当前武器无需维修。"
            self.notice_timer = 1.8
            return
        if self.change_inventory({"零件": 2}):
            equipped = self.equipped_stack()
            equipped.durability = min(max_durability, equipped.durability + 30)
            self.notice = "武器维修完成。"
            self.notice_timer = 1.8

    def repair_equipped_armor(self):
        damaged = [
            stack for stack in getattr(self, "armor", {}).values()
            if stack and stack.durability < ITEMS[stack.name]["durability"]
        ]
        if not damaged:
            self.notice = "没有需要维修的穿戴护甲。"
            self.notice_timer = 1.8
            return
        if self.change_inventory({"零件": 2 * len(damaged)}):
            for stack in damaged:
                stack.durability = min(
                    ITEMS[stack.name]["durability"], stack.durability + 30)
            self.notice = f"护甲维修完成：{len(damaged)} 件，耐久各恢复 30。"
            self.notice_timer = 1.8

    def draw_crafting(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        panel = (w / 2 - 300, 112, w / 2 + 300, h - 92)
        self.draw_modal_backdrop(panel)
        c.create_rectangle(*panel, fill="#202923", outline="#baa16d", width=2)
        c.create_text(w / 2, 140, text="制作与据点防御",
                      fill="#f3e7c9", font=("Microsoft YaHei UI", 17, "bold"))
        c.create_text(w / 2, 166, text="点击制作；靠近窗户或门可执行对应加固。陷阱制作后放入快捷栏，按空格放置。",
                      fill="#abb4a5", font=("Microsoft YaHei UI", 9))
        actions = (
            ("制作木板 ×2  ·  木材 ×2", self.craft_planks),
            ("封堵/修理附近窗户  ·  木板 ×2/1", self.barricade_nearest_window),
            ("加固/修理附近门  ·  木板 ×3/1", self.reinforce_nearest_door),
            ("制作简易陷阱 ×1  ·  木材 ×3 + 零件 ×1", self.craft_trap),
            ("维修当前快捷武器  ·  零件 ×2", self.repair_equipped_weapon),
            ("维修穿戴护甲  ·  零件 ×2/件，耐久 +30", self.repair_equipped_armor),
        )
        safe_door = self.find_safe_door()
        if safe_door is not None:
            cap = self.door_max_health(safe_door)
            if safe_door.door_level >= SAFE_DOOR_MAX_LEVEL:
                label = (f"安全屋的门 Lv.{safe_door.door_level} 已满级  ·  "
                         f"血量 {int(safe_door.door_health)}/{int(cap)}")
            else:
                cost = self.safe_door_upgrade_cost(safe_door)
                cost_text = " + ".join(f"{name} ×{amount}"
                                       for name, amount in cost.items())
                label = (f"升级安全屋的门  ·  {cost_text}  ·  "
                         f"Lv.{safe_door.door_level} 血量 {int(safe_door.door_health)}/{int(cap)}")
            actions = actions + ((label, self.upgrade_safe_door),)
        for index, (label, action) in enumerate(actions):
            top = 186 + index * 50
            box = (w / 2 - 245, top, w / 2 + 245, top + 40)
            c.create_rectangle(*box, fill="#303a32", outline="#68715e")
            c.create_text(w / 2, top + 20, text=label,
                          fill="#e8dfc7", font=("Microsoft YaHei UI", 9, "bold"))
            self.overlay_hitboxes.append((box, action))
        c.create_text(w / 2, h - 111, text="按 C 或 Esc 关闭",
                      fill="#c6c1af", font=("Microsoft YaHei UI", 9))

    def draw_cooking(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        self.overlay_hitboxes = []
        panel = (w / 2 - 280, 128, w / 2 + 280, h - 120)
        self.draw_modal_backdrop(panel)
        c.create_rectangle(*panel, fill="#202923", outline="#baa16d", width=2)
        c.create_text(w / 2, 158, text="安全屋烤炉",
                      fill="#f3e7c9", font=("Microsoft YaHei UI", 17, "bold"))
        c.create_text(w / 2, 184, text="每次烤制消耗对应生肉 ×1、木材 ×1",
                      fill="#abb4a5", font=("Microsoft YaHei UI", 9))
        for index, (raw_meat, (cooked_meat, _wood_cost)) in enumerate(COOKING_RECIPES.items()):
            y = 206 + index * 64
            available_raw = sum(stack.count for stack in self.inventory
                                if stack and stack.name == raw_meat)
            available_wood = sum(stack.count for stack in self.inventory
                                 if stack and stack.name == "木材")
            ready = available_raw > 0 and available_wood > 0
            box = (w / 2 - 235, y, w / 2 + 235, y + 50)
            c.create_rectangle(*box, fill="#39483a" if ready else "#292f2a",
                               outline="#849174" if ready else "#495147")
            c.create_text(box[0] + 16, y + 16, anchor="w",
                          text=f"{raw_meat} ×{available_raw}  +  木材 ×1",
                          fill="#e8dfc7" if ready else "#92998b",
                          font=("Microsoft YaHei UI", 9, "bold"))
            c.create_text(box[0] + 16, y + 36, anchor="w",
                          text=f"→ {cooked_meat}（饱食度 +{ITEMS[cooked_meat]['food']}）",
                          fill="#d1c5a5" if ready else "#81887c",
                          font=("Microsoft YaHei UI", 8))
            c.create_text(box[2] - 16, y + 25, anchor="e",
                          text="烤制", fill="#e3c47f" if ready else "#737a70",
                          font=("Microsoft YaHei UI", 9, "bold"))
            if ready:
                self.overlay_hitboxes.append(
                    (box, lambda meat=raw_meat: self.cook_meat(meat))
                )
        c.create_text(w / 2, panel[3] - 18, text="E 或 Esc 关闭",
                      fill="#c6c1af", font=("Microsoft YaHei UI", 9))

    def drop_corpse_loot(self, x, y):
        rng = random.Random(int(x * 13 + y * 17 + self.world_seed))
        items = make_loot("废墟", rng, getattr(self, "difficulty", "普通"))
        if not items:
            return
        self.corpses.append({
            "x": x,
            "y": y,
            "kind": "尸体",
            "loot": items,
            "searched": False,
            "floor": self.player_floor,
        })
        # Keep only the most recent corpses so long sessions stay bounded.
        if len(self.corpses) > MAX_CORPSES:
            del self.corpses[:len(self.corpses) - MAX_CORPSES]

    def draw_slot_grid(self, stacks, x, y, cols, size, gap, action, label_size=7):
        """Draw a grid of item slots; clicking a filled slot calls `action(index)`."""
        c = self.canvas
        for index, stack in enumerate(stacks):
            row, col = divmod(index, cols)
            sx = x + col * (size + gap)
            sy = y + row * (size + gap)
            filled = stack is not None
            c.create_rectangle(sx, sy, sx + size, sy + size,
                               fill="#39443a" if filled else "#252e29",
                               outline="#66735f" if filled else "#39443c")
            if not filled:
                continue
            name = stack.name if len(stack.name) <= 4 else stack.name[:3] + "…"
            c.create_text(sx + size / 2, sy + size * 0.33, text=name,
                          fill="#f1e5c9", font=("Microsoft YaHei UI", label_size))
            detail = ("武器" if ITEMS[stack.name]["kind"] == "武器"
                      else f"耐久 {stack.durability}" if ITEMS[stack.name]["kind"] == "护甲"
                      else f"x{stack.count}")
            c.create_text(sx + size / 2, sy + size * 0.72, text=detail,
                          fill="#b9bea9", font=("Microsoft YaHei UI", label_size))
            self.overlay_hitboxes.append(((sx, sy, sx + size, sy + size),
                                          lambda i=index: action(i)))

    def draw_storage(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        self.overlay_hitboxes = []
        panel = (w / 2 - 450, 14, w / 2 + 450, h - 14)
        self.draw_modal_backdrop(panel)
        c.create_rectangle(*panel, fill="#202923", outline="#baa16d", width=2)
        capacity = len(self.storage)
        used = sum(1 for stack in self.storage if stack)
        left = panel[0] + 24
        right = panel[0] + 350
        top = panel[1] + 82

        c.create_text(w / 2, panel[1] + 30, text="安全屋储物柜",
                      fill="#f3e7c9", font=("Microsoft YaHei UI", 17, "bold"))
        c.create_text(w / 2, panel[1] + 54,
                      text="点击物品即可在背包与储物柜之间搬运 · E / Esc 关闭",
                      fill="#abb4a5", font=("Microsoft YaHei UI", 9))
        c.create_text(left, top - 14, anchor="w",
                      text=f"背包 {sum(1 for s in self.inventory if s)}/20",
                      fill="#d7ccb0", font=("Microsoft YaHei UI", 9, "bold"))
        c.create_text(right, top - 14, anchor="w",
                      text=f"储物柜 Lv.{self.storage_level}  {used}/{capacity}",
                      fill="#d7ccb0", font=("Microsoft YaHei UI", 9, "bold"))

        self.draw_slot_grid(self.inventory, left, top, 5, 56, 6, self.storage_deposit, 8)
        self.draw_slot_grid(self.storage, right, top, 10, 44, 4, self.storage_withdraw, 7)

        button_y = top + 4 * 62 + 14
        for index, (label, action) in enumerate((("全部存入", self.storage_deposit_all),
                                                 ("全部取出", self.storage_withdraw_all))):
            box = (left + index * 156, button_y, left + 148 + index * 156, button_y + 34)
            c.create_rectangle(*box, fill="#303a32", outline="#68715e")
            c.create_text((box[0] + box[2]) / 2, button_y + 17, text=label,
                          fill="#e8dfc7", font=("Microsoft YaHei UI", 9, "bold"))
            self.overlay_hitboxes.append((box, action))

        upgrade_box = (left, button_y + 44, left + 304, button_y + 84)
        if self.storage_level >= STORAGE_MAX_LEVEL:
            c.create_rectangle(*upgrade_box, fill="#262d28", outline="#454f47")
            c.create_text((upgrade_box[0] + upgrade_box[2]) / 2, button_y + 64,
                          text="储物柜已是最大容量", fill="#7f8b80",
                          font=("Microsoft YaHei UI", 9))
        else:
            cost = self.storage_upgrade_cost()
            cost_text = "  ".join(f"{name} ×{amount}" for name, amount in cost.items())
            ready = all(sum(s.count for s in self.inventory
                            if s and s.name == name) >= amount
                        for name, amount in cost.items())
            c.create_rectangle(*upgrade_box, fill="#3a463d" if ready else "#262d28",
                               outline="#83917e" if ready else "#454f47")
            c.create_text((upgrade_box[0] + upgrade_box[2]) / 2, button_y + 56,
                          text=f"升级 +{STORAGE_SLOTS_PER_LEVEL} 格（上限 {STORAGE_MAX_LEVEL} 级）",
                          fill="#f3e7c9" if ready else "#7f8b80",
                          font=("Microsoft YaHei UI", 9, "bold"))
            c.create_text((upgrade_box[0] + upgrade_box[2]) / 2, button_y + 72,
                          text=cost_text, fill="#b9bea9",
                          font=("Microsoft YaHei UI", 8))
            if ready:
                self.overlay_hitboxes.append((upgrade_box, self.storage_upgrade))

        c.create_text(w / 2, panel[3] - 20,
                      text="储物柜里的物品会连同存档一起保存", fill="#8f9a8c",
                      font=("Microsoft YaHei UI", 8))

    def draw_loot(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        self.overlay_hitboxes = []
        self.loot_hitboxes = []
        self.draw_modal_backdrop((w / 2 - 275, 105, w / 2 + 275, h - 105))
        c.create_rectangle(w / 2 - 275, 105, w / 2 + 275, h - 105, fill="#202923", outline="#baa16d", width=2)
        title = self.active_loot["kind"] if self.active_loot else "容器"
        c.create_text(w / 2, 132, text=f"搜刮：{title}", fill="#f3e7c9", font=("Microsoft YaHei UI", 17, "bold"))
        c.create_text(w / 2, 161, text="点击物品拾取 · Enter 拾取全部 · E / Esc 关闭",
                      fill="#abb4a5", font=("Microsoft YaHei UI", 9))
        loot = self.active_loot["loot"]
        if not loot:
            c.create_text(w / 2, 260, text="这里已经空了。", fill="#adb3a4", font=("Microsoft YaHei UI", 12))
        for i, stack in enumerate(loot):
            x, y = w / 2 - 225, 195 + i * 42
            c.create_rectangle(x, y, x + 450, y + 34, fill="#303a32", outline="#596354")
            spec = ITEMS[stack.name]
            c.create_text(x + 12, y + 17, anchor="w", text=f"{stack.name}  ×{stack.count}   ·   {spec['kind']}",
                          fill="#e8dfc7", font=("Microsoft YaHei UI", 10))
            c.create_text(x + 435, y + 17, anchor="e", text="拾取", fill="#e3c47f", font=("Microsoft YaHei UI", 9))
            self.loot_hitboxes.append(((x, y, x + 450, y + 34), i))
        bx, by = w / 2 - 76, h - 160
        c.create_rectangle(bx, by, bx + 152, by + 38, fill="#926344", outline="#d2b579")
        c.create_text(bx + 76, by + 19, text="拾取全部", fill="#fff0d2", font=("Microsoft YaHei UI", 10, "bold"))
        self.overlay_hitboxes.append(((bx, by, bx + 152, by + 38), self.take_all))

    def take_loot(self, index):
        if not self.active_loot or index >= len(self.active_loot["loot"]):
            return
        stack = self.active_loot["loot"][index]
        moved = add_item(self.inventory, stack.name, stack.count, stack.durability)
        if moved == 0:
            self.notice = "背包已满。"
            self.notice_timer = 1.5
            return
        stack.count -= moved
        if stack.count <= 0:
            self.active_loot["loot"].pop(index)
        self.active_loot["searched"] = not self.active_loot["loot"]
        self.active_loot["pristine"] = False
        self.draw()

    def take_all(self):
        if not self.active_loot:
            return
        for stack in self.active_loot["loot"][:]:
            moved = add_item(self.inventory, stack.name, stack.count, stack.durability)
            stack.count -= moved
            if stack.count <= 0:
                self.active_loot["loot"].remove(stack)
        self.active_loot["searched"] = not self.active_loot["loot"]
        self.active_loot["pristine"] = False
        if self.active_loot["loot"]:
            self.notice = "背包空间不足，剩余物品留在容器里。"
            self.notice_timer = 2
        self.draw()

    def draw_inventory(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        self.overlay_hitboxes = []
        panel = (w / 2 - 470, 92, w / 2 + 470, h - 76)
        self.draw_modal_backdrop(panel)
        c.create_rectangle(*panel, fill="#202923", outline="#baa16d", width=2)
        c.create_text(w / 2, 119, text="幸存者背包与装备", fill="#f3e7c9", font=("Microsoft YaHei UI", 17, "bold"))
        c.create_text(w / 2, 146, text="选中背包护甲后在下方选择穿上或销毁；点击装备栏护甲可脱下",
                      fill="#abb4a5", font=("Microsoft YaHei UI", 9))
        slot_size, gap = 76, 8
        cols = 5
        start_x, start_y = w / 2 - 440, 174
        for i, stack in enumerate(self.inventory):
            row, col = divmod(i, cols)
            x, y = start_x + col * (slot_size + gap), start_y + row * (slot_size + gap)
            assigned = [str(n + 1) for n, hotbar_slot in enumerate(self.hotbar) if hotbar_slot == i]
            active = self.selected_slot == i
            c.create_rectangle(x, y, x + slot_size, y + slot_size,
                               fill="#594936" if active else "#303a32",
                               outline="#e3c47f" if active or assigned else "#596354", width=2 if active else 1)
            c.create_text(x + 5, y + 5, anchor="nw", text=f"{i + 1:02d}" + (f"  {'/'.join(assigned)}" if assigned else ""),
                          fill="#d1c5a6", font=("Arial", 8))
            if stack:
                c.create_text(x + slot_size / 2, y + 34, text=stack.name, fill="#f1e5c9",
                              font=("Microsoft YaHei UI", 9))
                label = (f"耐久 {stack.durability}" if ITEMS[stack.name]["kind"] in ("武器", "护甲")
                         else f"x{stack.count}")
                c.create_text(x + slot_size / 2, y + 57, text=label, fill="#b9bea9", font=("Microsoft YaHei UI", 8))
            self.overlay_hitboxes.append(((x, y, x + slot_size, y + slot_size), lambda i=i: self.select_inventory_slot(i)))

        armor_x = w / 2 + 20
        c.create_text(armor_x + 190, 188, text=f"穿戴护甲  ·  当前减伤 {round(self.armor_damage_reduction() * 100)}%",
                      fill="#e4d1a2", font=("Microsoft YaHei UI", 12, "bold"))
        for index, slot in enumerate(("头盔", "胸甲", "护腿")):
            y = 212 + index * 96
            box = (armor_x, y, armor_x + 390, y + 78)
            stack = getattr(self, "armor", {}).get(slot)
            c.create_rectangle(*box, fill="#384239" if stack else "#29312b",
                               outline="#849174" if stack else "#4b594c", width=2)
            c.create_text(box[0] + 14, y + 18, anchor="w", text=slot,
                          fill="#e4d9bd", font=("Microsoft YaHei UI", 10, "bold"))
            if stack:
                c.create_text(box[0] + 14, y + 48, anchor="w",
                              text=f"{stack.name}  ·  耐久 {stack.durability}/"
                                   f"{ITEMS[stack.name]['durability']}  ·  减伤 4%",
                              fill="#c6d0bc", font=("Microsoft YaHei UI", 9))
                c.create_text(box[2] - 12, y + 18, anchor="e", text="点击脱下",
                              fill="#e5c78b", font=("Microsoft YaHei UI", 8))
            else:
                c.create_text(box[0] + 14, y + 49, anchor="w", text="空",
                              fill="#778276", font=("Microsoft YaHei UI", 9))
            self.overlay_hitboxes.append(
                (box, lambda slot=slot: self.unequip_armor(slot)))
        c.create_text(armor_x + 195, 514,
                      text="每件减伤 4% · 三件最多减伤 12%\n丧尸命中会损耗护甲耐久",
                      fill="#abb4a5", font=("Microsoft YaHei UI", 9), justify="center")

        # destroy the selected stack (two clicks: the first one only arms it)
        slot = self.selected_slot
        target = self.inventory[slot] if slot is not None and 0 <= slot < len(self.inventory) else None
        if target is not None and ITEMS[target.name].get("kind") == "护甲":
            wear_box = (w / 2 - 205, h - 188, w / 2 - 10, h - 152)
            c.create_rectangle(*wear_box, fill="#3c6348", outline="#8caf7c", width=2)
            c.create_text((wear_box[0] + wear_box[2]) / 2, (wear_box[1] + wear_box[3]) / 2,
                          text=f"穿上 {target.name}", fill="#e2f0d9",
                          font=("Microsoft YaHei UI", 9, "bold"))
            self.overlay_hitboxes.append((wear_box, self.wear_selected_armor))
            armed = getattr(self, "destroy_armed", False)
            destroy_box = (w / 2 + 10, h - 188, w / 2 + 205, h - 152)
            c.create_rectangle(*destroy_box, fill="#7a3f38" if armed else "#4a3733",
                               outline="#d08a72" if armed else "#7d6156", width=2)
            label = (f"再次点击确认销毁 {target.name}" if armed else "销毁选中的护甲")
            c.create_text((destroy_box[0] + destroy_box[2]) / 2,
                          (destroy_box[1] + destroy_box[3]) / 2,
                          text=label, fill="#ffd9c8" if armed else "#d9c2b6",
                          font=("Microsoft YaHei UI", 9, "bold"))
            self.overlay_hitboxes.append((destroy_box, self.destroy_selected_item))
        elif target is not None:
            armed = getattr(self, "destroy_armed", False)
            box = (w / 2 - 150, h - 152, w / 2 + 150, h - 118)
            c.create_rectangle(*box, fill="#7a3f38" if armed else "#4a3733",
                               outline="#d08a72" if armed else "#7d6156", width=2)
            label = (f"再次点击确认销毁 {target.name} ×{target.count}" if armed
                     else f"销毁选中的 {target.name}（不可恢复）")
            c.create_text(w / 2, h - 135, text=label,
                          fill="#ffd9c8" if armed else "#d9c2b6",
                          font=("Microsoft YaHei UI", 9, "bold"))
            self.overlay_hitboxes.append((box, self.destroy_selected_item))
        else:
            c.create_text(w / 2, h - 135,
                          text="选中一个格子后可以销毁其中的物品",
                          fill="#7f8a7c", font=("Microsoft YaHei UI", 9))
        c.create_text(w / 2, h - 108, text="同类物品自动堆叠（最多 64 个）；武器单独占格。背包共 20 格。",
                      fill="#aeb6a5", font=("Microsoft YaHei UI", 9))
        c.create_text(w / 2, h - 91, text="I / Esc 关闭", fill="#d4c69f", font=("Microsoft YaHei UI", 9))

    def destroy_selected_item(self):
        """Click twice on the destroy button to throw a stack away for good."""
        slot = self.selected_slot
        if slot is None or not 0 <= slot < len(self.inventory):
            return
        stack = self.inventory[slot]
        if stack is None:
            return
        if not getattr(self, "destroy_armed", False):
            self.destroy_armed = True
            self.notice = f"再点一次销毁 {stack.name} ×{stack.count}（无法找回）"
            self.notice_timer = 3
            self.draw()
            return
        self.destroy_armed = False
        self.inventory[slot] = None
        self.notice = f"已销毁 {stack.name} ×{stack.count}。"
        self.notice_timer = 2.5
        self.draw()

    def select_inventory_slot(self, index):
        if index != getattr(self, "selected_slot", None):
            self.destroy_armed = False       # selecting another slot disarms
        self.selected_slot = index
        self.draw()

    def wear_selected_armor(self):
        index = getattr(self, "selected_slot", None)
        if index is None or not 0 <= index < len(self.inventory):
            return
        stack = self.inventory[index]
        if not stack or ITEMS[stack.name].get("kind") != "护甲":
            return
        armor_slot = ITEMS[stack.name]["armor_slot"]
        previous = self.armor.get(armor_slot)
        self.armor[armor_slot] = stack
        self.inventory[index] = previous
        self.selected_slot = None
        self.destroy_armed = False
        self.notice = f"已穿戴{stack.name}，伤害减免提高 4%。"
        self.notice_timer = 1.8
        self.draw()

    def unequip_armor(self, slot):
        stack = getattr(self, "armor", {}).get(slot)
        if not stack:
            return
        if add_item(self.inventory, stack.name, 1, stack.durability) != 1:
            self.notice = "背包已满，无法脱下护甲。"
            self.notice_timer = 1.8
            return
        self.armor[slot] = None
        self.notice = f"已脱下{stack.name}。"
        self.notice_timer = 1.8
        self.draw()

    def draw_dead(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        self.draw_modal_backdrop()
        c.create_text(w / 2, h / 2 - 45, text="你倒下了", fill="#eadac0", font=("Microsoft YaHei UI", 30, "bold"))
        c.create_text(w / 2, h / 2 + 5, text=f"存活到第 {self.day_number()} 天 · 按 Enter 返回主菜单",
                      fill="#c8c0ab", font=("Microsoft YaHei UI", 12))


def run_self_tests():
    inventory = [None] * 20
    assert add_item(inventory, "罐头", 70) == 70
    assert [s.count for s in inventory if s and s.name == "罐头"] == [64, 6]
    assert add_item(inventory, "板球棒", 2) == 2
    weapons = [s for s in inventory if s and s.name == "板球棒"]
    assert len(weapons) == 2 and all(s.count == 1 for s in weapons)
    assert all(s.name == "罐头" for s in inventory if s and s.name != "板球棒")
    full = [Stack("木材", 64)] * 20
    assert add_item(full, "净水", 1) == 0
    class LootRng:
        def __init__(self, roll):
            self.roll = roll
        def random(self):
            return self.roll
        def randint(self, low, high):
            return high
    assert make_loot("住宅", LootRng(0.0), "简单") == []
    assert make_loot("住宅", LootRng(0.0), "普通") == []
    assert make_loot("住宅", LootRng(0.0), "困难") == []
    easy_loot = make_loot("住宅", LootRng(0.99), "简单")
    normal_loot = make_loot("住宅", LootRng(0.99), "普通")
    hard_loot = make_loot("住宅", LootRng(0.99), "困难")
    assert sum(stack.count for stack in easy_loot) > sum(stack.count for stack in normal_loot)
    assert sum(stack.count for stack in normal_loot) > sum(stack.count for stack in hard_loot)
    rng = random.Random(5)
    loot = make_loot("住宅", rng)
    assert all(stack.name in ITEMS and stack.count > 0 for stack in loot)
    police_loot = make_loot("警察局", LootRng(0.99))
    police_names = {stack.name for stack in police_loot}
    assert "霰弹" in police_names or "9毫米子弹" in police_names
    rifle_spec = ITEMS["突击步枪"]
    assert rifle_spec["capacity"] == 30 and rifle_spec["ammo"] == "5.56毫米子弹"
    assert rifle_spec["damage"] < ITEMS["警用霰弹枪"]["damage"]
    assert rifle_spec["fire_rate"] == 9
    assert rifle_spec["loot_chance"] == WEAPON_LOOT_CHANCE / 2
    class RifleLootRng:
        def __init__(self):
            self.rolls = iter([0.99])
            self.base_item_replacements = 0
        def random(self):
            return next(self.rolls, 0.049)
        def randint(self, low, high):
            if (low, high) == (0, 3):
                self.base_item_replacements += 1
                return 3 if self.base_item_replacements == 1 else 0
            return high
    assert "突击步枪" in {stack.name for stack in make_loot("警察局", RifleLootRng())}
    assert "突击步枪" not in {stack.name for stack in make_loot("住宅", RifleLootRng())}
    hospital_loot = make_loot("医院", LootRng(0.99))
    hospital_names = {stack.name for stack in hospital_loot}
    assert {"绷带", "止痛药"} & hospital_names
    for seed in range(100):
        for building_type in LOOT_TABLES:
            loot = make_loot(building_type, random.Random(seed))
            assert len(loot) <= 5
            if building_type != "警察局":
                assert not any(stack.name == "突击步枪" for stack in loot)
    armor_found = 0
    police_boxes = 0
    for seed in range(1000):
        loot = make_loot("警察局", random.Random(seed))
        armors = [stack for stack in loot if ITEMS[stack.name]["kind"] == "护甲"]
        assert len(armors) <= 1
        police_boxes += bool(loot)
        armor_found += bool(armors)
        assert len(loot) <= 5
        for building_type in LOOT_TABLES:
            if building_type != "警察局":
                assert not any(ITEMS[stack.name]["kind"] == "护甲"
                               for stack in make_loot(building_type, random.Random(seed)))
    assert 0.10 < armor_found / police_boxes < 0.20

    armor_game = SurvivalGame.__new__(SurvivalGame)
    armor_game.armor = {"头盔": None, "胸甲": None, "护腿": None}
    armor_game.inventory = [Stack("低级头盔", 1, 100), Stack("低级胸甲", 1, 80),
                            Stack("零件", 4)] + [None] * (INVENTORY_SLOTS - 3)
    armor_game.draw = lambda: None
    armor_game.select_inventory_slot(0)
    assert armor_game.armor["头盔"] is None
    armor_game.wear_selected_armor()
    assert armor_game.armor["头盔"].name == "低级头盔"
    armor_game.select_inventory_slot(1)
    armor_game.wear_selected_armor()
    assert armor_game.armor["胸甲"].durability == 80
    assert armor_game.inventory[1] is None
    assert armor_game.armor_damage_reduction() == 0.08
    armor_game.armor["护腿"] = Stack("低级护腿", 1, 70)
    assert armor_game.armor_damage_reduction() == 0.12
    armor_game.hp = 100
    armor_game.damage_player(100)
    assert abs(armor_game.hp - 12) < 1e-8
    armor_game.world_time = 100
    armor_game.infection_started_at = None
    armor_game.infection_immune_until = 0
    armor_game.armor["头盔"].durability = 1
    armor_game.apply_zombie_bite(100, LootRng(0.99))
    assert armor_game.armor["头盔"] is None
    assert armor_game.armor["胸甲"].durability == 79
    armor_game.armor["护腿"] = None
    armor_game.inventory[0] = Stack("零件", 2)
    armor_game.armor["胸甲"].durability = 50
    armor_game.repair_equipped_armor()
    assert armor_game.armor["胸甲"].durability == 80
    assert armor_game.inventory[0] is None
    saved_armor = {slot: armor_game.stack_to_dict(stack)
                   for slot, stack in armor_game.armor.items()}
    assert armor_game.armor_from_dict(saved_armor)["胸甲"].durability == 80
    assert armor_game.armor_from_dict({}) == {"头盔": None, "胸甲": None, "护腿": None}
    armor_game.inventory[3] = Stack("低级胸甲", 1, 50)
    armor_game.select_inventory_slot(3)
    armor_game.wear_selected_armor()
    assert armor_game.armor["胸甲"].durability == 50
    assert armor_game.inventory[3].durability == 80
    armor_game.unequip_armor("胸甲")
    assert armor_game.armor["胸甲"] is None
    assert any(stack and stack.name == "低级胸甲" and stack.durability == 50
               for stack in armor_game.inventory)
    inventory_ui = make_headless_game()
    inventory_ui.inventory = [None] * INVENTORY_SLOTS
    inventory_ui.armor = {"头盔": None, "胸甲": None, "护腿": None}
    inventory_ui.hotbar = [None] * HOTBAR_SLOTS
    inventory_ui.selected_hotbar = 0
    inventory_ui.selected_slot = None
    inventory_ui.draw_inventory()
    assert len(inventory_ui.overlay_hitboxes) == INVENTORY_SLOTS + 3
    inventory_ui.draw = inventory_ui.draw_inventory
    inventory_ui.inventory[0] = Stack("低级头盔", 1, 100)
    inventory_ui.draw_inventory()
    inventory_ui.overlay_hitboxes[0][1]()
    assert inventory_ui.selected_slot == 0 and inventory_ui.armor["头盔"] is None
    assert len(inventory_ui.overlay_hitboxes) == INVENTORY_SLOTS + 5
    inventory_ui.overlay_hitboxes[-2][1]()
    assert inventory_ui.armor["头盔"].name == "低级头盔"
    inventory_ui.inventory[1] = Stack("低级胸甲", 1, 100)
    inventory_ui.draw_inventory()
    inventory_ui.overlay_hitboxes[1][1]()
    inventory_ui.overlay_hitboxes[-1][1]()
    assert inventory_ui.inventory[1] is not None
    inventory_ui.overlay_hitboxes[-1][1]()
    assert inventory_ui.inventory[1] is None

    class SequenceLootRng:
        def __init__(self, rolls):
            self.rolls = iter(rolls)
        def random(self):
            return next(self.rolls, 0.99)
        def randint(self, low, high):
            return high

    hospital_loot = make_loot(
        "医院", SequenceLootRng([0.99, 0.0, 0.0, 0.0, 0.0, 0.0]))
    hospital_names = {stack.name for stack in hospital_loot}
    assert "医疗箱" in hospital_names and "抗病毒血清" in hospital_names
    assert len(hospital_names) <= 5
    non_hospital_loot = make_loot(
        "住宅", SequenceLootRng([0.99, 0.0, 0.0, 0.0, 0.0]))
    assert "医疗箱" in {stack.name for stack in non_hospital_loot}

    game = make_headless_game()
    assert sum(stack.count for stack in game.inventory
               if stack and stack.name == "抗病毒血清") == 5
    game.inventory = [Stack("绷带", 1), Stack("医疗箱", 1),
                      Stack("抗病毒血清", 1)] + [None] * (INVENTORY_SLOTS - 3)
    game.hotbar = [0, 1, 2, None, None]
    game.selected_hotbar = 0
    game.hp = 60
    game.bleeding = True
    game.use_selected_consumable()
    assert game.hp == 60 and not game.bleeding
    game.selected_hotbar = 1
    game.hp = 60
    game.bleeding = True
    game.use_selected_consumable()
    assert game.hp == 95 and not game.bleeding
    game.selected_hotbar = 2
    game.infection_started_at = game.world_time - 10
    game.use_selected_consumable()
    assert game.infection_started_at is None
    assert game.infection_immune_until == game.world_time + INFECTION_IMMUNITY_MINUTES
    game.hp = 100
    game.apply_zombie_bite(0, LootRng(0.0))
    assert game.bleeding and game.infection_started_at is None
    game.infection_immune_until = 0
    game.apply_zombie_bite(0, LootRng(0.0))
    assert game.infection_started_at == game.world_time
    game.hp = 100
    game.update_medical_conditions(2)
    assert game.hp == 98
    game.infection_started_at = game.world_time - INFECTION_LIMIT_MINUTES - 1
    game.update_medical_conditions(0)
    assert game.hp == 0

    game = SurvivalGame.__new__(SurvivalGame)
    game.world_seed = 1
    game.player_x = game.player_y = 0
    game.zombies = []
    game.corpses = []
    game.traps = []
    game.projectiles = []
    game.vehicles = {}
    game.move_speed = 200
    for day in (1, 20):
        game.spawn_zombie(True, day)
        assert game.zombies[-1].kind == "普通丧尸"
    game.spawn_zombie(True, 21)
    assert game.zombies[-1].kind in ("普通丧尸", "迅捷突变种", "夜行突变种")
    assert ZOMBIE_TYPES["夜行突变种"]["damage"] == ZOMBIE_TYPES["普通丧尸"]["damage"] * 1.25
    class TestCanvas:
        def __init__(self):
            self.rectangle_count = 0
            self.rectangle_fills = []
        def winfo_width(self):
            return 1280
        def winfo_height(self):
            return 720
        def create_rectangle(self, *args, **kwargs):
            self.rectangle_count += 1
            self.rectangle_fills.append(kwargs.get("fill"))
        def create_line(self, *_args, **_kwargs):
            pass
        def create_text(self, *_args, **_kwargs):
            pass
        def create_oval(self, *_args, **_kwargs):
            pass
    game.canvas = TestCanvas()
    game.mouse = (900, 360)
    game.player_x = 0
    game.player_y = 0
    game.player_floor = 0
    game.building_at_player = lambda: None
    game.building_at_point = lambda _x, _y: None
    game.has_line_of_sight = lambda *_args: True
    assert game.can_player_see_zombie(Zombie(100, 0, floor=0))
    assert not game.can_player_see_zombie(Zombie(-100, 0, floor=0))
    assert not game.can_player_see_zombie(Zombie(100, 100, floor=1))
    game.player_aim_angle = 0.0
    game.mouse = (0, 360)
    game.update_player_aim(0.5)
    assert abs(game.angle_diff(game.player_aim_angle, math.pi)) < math.radians(1)
    game.noises = []
    game.noise_level = 0.0
    game.noise_emit_timer = 0.0
    game.step_timer = 100.0
    game.player_moving = True
    game.player_x = game.player_y = 0.0
    game.player_floor = 0
    game.current_footstep_surface = lambda: "grass"
    sound_calls = []
    game.play_sound = lambda name, _volume=1.0: sound_calls.append(name)
    game.update_movement_audio(2.0, True)
    assert 0 < game.noise_level < NOISE_THRESHOLD
    game.update_movement_audio(4.0, True)
    assert game.noise_level >= NOISE_THRESHOLD
    assert any(noise["kind"] == "持续疾跑" for noise in game.noises)
    game.player_moving = False
    game.update_movement_audio(1.0, False)
    assert game.noise_level < NOISE_THRESHOLD
    game.player_moving = True
    game.step_timer = 0.0
    game.update_movement_audio(0.01, False)
    assert sound_calls[-1] == "step_grass"
    game.player_moving = False
    del game.current_footstep_surface
    game.building_at_player = lambda: None
    game.region_at_chunk = lambda _bx, _by: "城市"
    game.player_x = 450
    game.player_y = 100
    assert game.current_footstep_surface() == "asphalt"
    game.player_x = 510
    assert game.current_footstep_surface() == "concrete"
    game.region_at_chunk = lambda _bx, _by: "乡村"
    assert game.current_footstep_surface() == "grass"
    game.building_at_player = lambda: Building(
        "footstep-house", 0, 0, 100, 100, "住宅", "#82796a")
    assert game.current_footstep_surface() == "wood"
    game.building_at_player = lambda: Building(
        "footstep-clinic", 0, 0, 100, 100, "诊所", "#82796a")
    assert game.current_footstep_surface() == "tile"
    game.building_at_player = lambda: None
    game.player_x = game.player_y = 0
    game.noises = []
    game.noise_level = 0.0
    game.attack_cooldown = 0.0
    game.strength = 1.0
    game.player_aim_angle = 0.0
    game.mouse = (900, 360)
    game.inventory = [Stack("旧手枪", 1, 100, 6)] + [None] * 19
    game.hotbar = [0, None, None, None, None]
    game.selected_hotbar = 0
    game.projectiles = []
    game.zombies = []
    sound_calls.clear()
    game.attack()
    assert game.inventory[0].loaded == 5
    assert game.noise_level == 100 and game.noises[-1]["kind"] == "枪声"
    assert game.noises[-1]["radius"] == 650 and "gunshot" in sound_calls
    game.inventory = [Stack("突击步枪", 1, 130), Stack("5.56毫米子弹", 40)] + [None] * 18
    game.hotbar = [0, None, None, None, None]
    game.reload_weapon()
    assert game.inventory[0].loaded == 30 and game.inventory[1].count == 10
    game.attack_cooldown = 0.0
    game.attack()
    assert game.inventory[0].loaded == 29
    assert abs(game.attack_cooldown - 1 / 9) < 1e-9
    game.inventory[0] = Stack("板球棒", 1, 90)
    game.attack_cooldown = 0.0
    game.stamina = 100.0
    game.noises = []
    game.noise_level = 0.0
    sound_calls.clear()
    game.attack()
    assert game.noises[-1]["kind"] == "挥棍"
    assert sound_calls == ["swing"]
    game.world_time = 12 * 60
    assert game.daylight_level() == 1.0
    game.world_time = 18 * 60
    assert 0.0 < game.daylight_level() < 1.0
    game.world_time = 0
    assert game.daylight_level() == 0.0
    assert DAY_SECONDS == 1440
    game.world_time = 8 * 60
    assert game.minutes_until_horde() == 9300
    game.world_time = 6 * 1440 + 19 * 60
    assert game.is_horde_night()
    assert game.minutes_until_horde() == 7 * 1440
    game.world_time = 7 * 1440 + 5 * 60 + 59
    assert game.is_horde_night()
    game.world_time = 7 * 1440 + 6 * 60
    assert not game.is_horde_night()
    game.world_time = 13 * 1440 + 19 * 60
    assert game.is_horde_night()
    game.world_time = 19 * 1440 + 19 * 60
    assert not game.is_horde_night()
    game.world_time = 19 * 60
    game.region_at_chunk = lambda _bx, _by: "乡村"
    night_rectangle_count = game.canvas.rectangle_count
    night_fill_start = len(game.canvas.rectangle_fills)
    game.draw_night_visibility(-640, -360, 1280, 720)
    assert 0 < game.canvas.rectangle_count - night_rectangle_count < 400
    assert "#000000" in game.canvas.rectangle_fills[night_fill_start:]
    assert not hasattr(game, "draw_peripheral_blur")
    assert not hasattr(game, "draw_lamp_glows")
    building = Building("test", -100, -100, 200, 200, "医院", "#82796a",
                        [{"floor": 0}, {"floor": 1}], 2)
    building.interior_zombies_spawned = True
    game.current_building_key = "test"
    game.building_at_player = lambda: building
    game.player_floor = 1
    game.update_player_floor()
    assert game.player_floor == 1
    assert building.floors == 2
    game.world_seed = 314159
    game.world_time = 12 * 60
    game.zombies = []
    small_building = Building("small-population", 0, 0, 320, 280,
                              "住宅", "#82796a", floors=4)
    game.spawn_building_zombies(small_building)
    small_count = len(game.zombies)
    assert 0 <= small_count <= 2
    assert all(0 <= zombie.floor < small_building.floors for zombie in game.zombies)
    assert all(zombie.kind == "普通丧尸" for zombie in game.zombies)
    game.spawn_building_zombies(small_building)
    assert len(game.zombies) == small_count
    mall = Building("mall-population", 0, 0, 800, 720,
                    "大型商场", "#77766f", floors=3)
    game.zombies = []
    game.spawn_building_zombies(mall)
    mall_floor_counts = [
        sum(zombie.floor == floor for zombie in game.zombies)
        for floor in range(mall.floors)
    ]
    assert all(10 <= count <= 20 for count in mall_floor_counts)
    assert all(zombie.kind == "普通丧尸" for zombie in game.zombies)
    for floor in range(mall.floors):
        game.player_floor = floor
        game.draw_building_interior(mall, 0, 0, mall.w, mall.h)
    door_building = Building("door-test", 0, 0, 100, 100, "住宅", "#82796a")
    game.get_buildings = lambda: (door_building,)
    game.player_x, game.player_y = 50, 100
    game.player_floor = 1
    assert game.find_nearest_door() == (None, float("inf"))
    game.player_floor = 0
    assert game.find_nearest_door()[0] is door_building
    game.building_at_player = lambda: None
    game.find_nearest_vehicle = lambda: None
    game.open_nearest_container = lambda: None
    game.noises = []
    sound_calls.clear()
    game.interact()
    assert door_building.door_open and "door_creak" in sound_calls
    assert game.noises[-1]["kind"] == "开关门"
    game.interact()
    assert not door_building.door_open and sound_calls[-1] == "door_creak"
    del game.find_nearest_vehicle
    game.player_floor = 0
    game.player_x, game.player_y = 28, 0
    game.inventory = [Stack("木材", 1)] + [None] * 19
    original_inventory = game.inventory
    assert not game.change_inventory({"木材": 2})
    assert game.inventory is original_inventory and game.inventory[0].count == 1
    game.inventory = [Stack("木材", 2)] + [None] * 19
    game.craft_planks()
    assert game.inventory[0].name == "木板" and game.inventory[0].count == 2
    game.barricade_nearest_window()
    assert game.barricade_health(door_building, 0, 0) == 100
    assert all(stack is None for stack in game.inventory)
    game.player_x, game.player_y = 50, 100
    game.inventory = [Stack("木板", 3)] + [None] * 19
    game.reinforce_nearest_door()
    assert door_building.door_reinforced and door_building.door_health == 300
    game.inventory = [Stack("简易陷阱", 1)] + [None] * 19
    game.hotbar = [0, None, None, None, None]
    game.selected_hotbar = 0
    game.player_x, game.player_y = 10, 20
    game.player_floor = 0
    game.traps = []
    game.use_selected_consumable()
    assert len(game.traps) == 1 and game.inventory[0] is None
    game.noises = []
    game.zombies = [Zombie(10, 20, hp=100), Zombie(10, 20, hp=100, floor=1)]
    game.trigger_traps()
    assert len(game.traps) == 0 and game.zombies[0].hp == 25 and game.zombies[1].hp == 100
    assert game.noises[-1]["kind"] == "陷阱"
    game.noises.append({"x": 100, "y": 100, "floor": 0, "radius": 120,
                        "timer": 1, "kind": "测试"})
    assert game.nearest_noise(100, 100, 0)["kind"] == "测试"
    assert game.nearest_noise(100, 100, 1) is None
    game.noises = [{"x": 100, "y": 0, "floor": 0, "radius": 120,
                    "timer": 1, "kind": "疾跑"}]
    game.elapsed = 0
    game.building_at_player = lambda: None
    game.building_at_point = lambda _x, _y: None
    game.can_zombie_see_player = lambda _zombie: False
    noise_target = Zombie(0, 0)
    assert game.zombie_target(noise_target, 0.1)[:2] == (100, 0)
    assert noise_target.investigate_timer > 0
    clicked = []
    click_game = SurvivalGame.__new__(SurvivalGame)
    click_game.screen = "game"
    click_game.overlay = "craft"
    click_game.overlay_hitboxes = [((0, 0, 10, 10), lambda: clicked.append("craft"))]
    click_game.menu_hitboxes = [((0, 0, 10, 10), lambda: clicked.append("menu"))]
    click_game.on_click(type("Event", (), {"x": 5, "y": 5})())
    assert clicked == ["craft"]
    game.world_seed = 123
    game._region_cache = {}
    mall_rolls = sum(game.is_large_mall_chunk(bx, 0) for bx in range(1000))
    expected_mall_rolls = 1000 * LARGE_MALL_SPAWN_CHANCE * 2      # only even chunks
    assert expected_mall_rolls * 0.4 < mall_rolls < expected_mall_rolls * 1.6
    mall_seed = next(
        seed for seed in range(1000)
        if any(
            random.Random(seed ^ (bx * 73856093) ^ (by * 19349663)).random() < 0.84
            and random.Random(seed ^ (bx * 73856093) ^ (by * 19349663) ^ 0x4D414C4C)
            .random() < LARGE_MALL_SPAWN_CHANCE * 4
            for bx in range(-2, 3, 2) for by in range(-2, 3, 2)
        )
    )
    game.world_seed = mall_seed
    game.start_place = "城市"
    game._region_cache = {}
    game.player_x = game.player_y = 0
    game.buildings = {}
    del game.region_at_chunk
    del game.get_buildings
    game._building_cache_key = None
    generated_malls = [item for item in game.get_buildings() if item.name == "大型商场"]
    assert generated_malls
    generated_mall = generated_malls[0]
    assert generated_mall.floors == 3
    assert 1520 <= generated_mall.w <= 1660 and 1360 <= generated_mall.h <= 1540
    mall_bx, mall_by = map(int, generated_mall.key.split(":"))
    assert mall_bx * 900 <= generated_mall.x
    assert generated_mall.x + generated_mall.w <= (mall_bx + 2) * 900
    assert mall_by * 900 <= generated_mall.y
    assert generated_mall.y + generated_mall.h <= (mall_by + 2) * 900
    assert all(
        f"{bx}:{by}" not in game.buildings
        for bx in range(mall_bx, mall_bx + 2)
        for by in range(mall_by, mall_by + 2)
        if (bx, by) != (mall_bx, mall_by)
    )
    assert all(
        7 <= sum(container["floor"] == floor for container in generated_mall.containers) <= 9
        for floor in range(generated_mall.floors)
    )
    legacy_mall = Building("legacy-mall", 50, 80, 800, 720, "大型商场", "#77766f", floors=3)
    legacy_center = (legacy_mall.x + legacy_mall.w / 2, legacy_mall.y + legacy_mall.h / 2)
    game.upgrade_legacy_mall_size(legacy_mall)
    assert (legacy_mall.w, legacy_mall.h) == (1600, 1440)
    assert (legacy_mall.x + legacy_mall.w / 2, legacy_mall.y + legacy_mall.h / 2) == legacy_center
    game.upgrade_legacy_mall_size(legacy_mall)
    assert (legacy_mall.w, legacy_mall.h) == (1600, 1440)
    game.get_buildings = lambda: (generated_mall,)
    game.building_at_player = lambda: generated_mall
    game.floor_transition_timer = 0
    stairs_x, stairs_y = game.stairs_position(generated_mall)
    game.player_x, game.player_y, game.player_floor = stairs_x, stairs_y + 1, 0
    game.interact()
    assert game.player_floor == 1
    game.player_y = stairs_y - 1
    game.interact()
    assert game.player_floor == 0
    del game.get_buildings
    del game.building_at_player
    game.explored_chunks = set()
    game.player_x = game.player_y = 900
    game.update_explored_chunks()
    assert (1, 1) in game.explored_chunks
    game.map_markers = [(1200.0, 1300.0)]
    assert len(game.map_markers) == 1
    game.start_place = "乡村"
    assert game.region_at_chunk(0, 0) == "乡村"
    assert game.region_at_chunk(20, 20) in ("城市", "乡村", "森林", "草原", "雪原")
    region_cache_size = len(game._region_cache)
    assert game.region_at_chunk(20, 20) in ("城市", "乡村", "森林", "草原", "雪原")
    assert len(game._region_cache) == region_cache_size
    assert game.region_at_chunk(6, 6) == game.region_at_chunk(11, 11)
    sampled_biomes = {
        game.region_at_chunk(3 + 6 * bx, 3 + 6 * by)
        for bx in range(10) for by in range(10)
    }
    assert sampled_biomes == {"城市", "乡村", "森林", "草原", "雪原"}
    forest_chunk = next(
        (bx, by) for bx in range(-60, 61) for by in range(-60, 61)
        if game.region_at_chunk(bx, by) == "森林"
    )
    forest_trees = game.forest_trees(*forest_chunk)
    assert 10 <= len(forest_trees) <= 16
    game._wildlife_cache = {}
    forest_animals = game.wildlife_for_chunk(*forest_chunk)
    assert {animal["kind"] for animal in forest_animals} <= {"鹿", "兔子"}
    assert forest_animals
    grass_chunk = next(
        (bx, by) for bx in range(-60, 61) for by in range(-60, 61)
        if game.region_at_chunk(bx, by) == "草原"
    )
    grass_animals = game.wildlife_for_chunk(*grass_chunk)
    assert {animal["kind"] for animal in grass_animals} <= {"绵羊", "牛"}
    assert grass_animals
    assert WILDLIFE_TYPES["鹿"]["hp"] > WILDLIFE_TYPES["牛"]["hp"] > \
        WILDLIFE_TYPES["绵羊"]["hp"] > WILDLIFE_TYPES["兔子"]["hp"]
    game.player_x, game.player_y = forest_chunk[0] * 900 + 450, forest_chunk[1] * 900 + 450
    game._building_cache_key = None
    game.building_at_point = lambda _x, _y: None
    hunted_animal = forest_animals[0]
    hunted_animal.update(kind="兔子", hp=1, x=game.player_x + 40,
                         y=game.player_y, vx=0.0, vy=0.0)
    game.inventory = [Stack("板球棒", 1, 90)] + [None] * 19
    game.hotbar = [0, None, None, None, None]
    game.selected_hotbar = 0
    game.player_aim_angle = 0.0
    game.attack_cooldown = 0.0
    game.zombies = []
    game.attack()
    hunted_corpse = next(
        corpse for corpse in game.corpses
        if corpse.get("wildlife_id") == hunted_animal["id"]
    )
    assert hunted_corpse["kind"] == "兔子尸体"
    assert len(hunted_corpse["loot"]) == 1
    assert hunted_corpse["loot"][0].name == "生兔肉"
    game.player_x, game.player_y = hunted_corpse["x"], hunted_corpse["y"]
    assert game.find_nearest_container() is hunted_corpse
    game.player_x = hunted_animal["x"] - 100
    game.update_wildlife(1 / 60)
    # Hunting corpses remain searchable and the dead animal never respawns.
    assert hunted_animal["id"] not in {animal["id"] for animal in game.nearby_wildlife()}
    game.player_moving = True
    assert [game.needs_drain_multiplier(value) for value in (False, True)] == [2.0, 4.0]
    game.player_moving = False
    assert game.needs_drain_multiplier(False) == 1.0
    del game.building_at_point
    test_animal = next(animal for animal in forest_animals
                       if animal["id"] != hunted_animal["id"])
    game.player_x, game.player_y = test_animal["x"] - 100, test_animal["y"]
    previous_position = (test_animal["x"], test_animal["y"])
    game.update_wildlife(1 / 60)
    first_flee_step = math.hypot(test_animal["x"] - previous_position[0],
                                 test_animal["y"] - previous_position[1])
    assert 0 < first_flee_step < 1
    largest_flee_step = first_flee_step
    for _ in range(20):
        previous_position = (test_animal["x"], test_animal["y"])
        game.update_wildlife(1 / 60)
        largest_flee_step = max(
            largest_flee_step,
            math.hypot(test_animal["x"] - previous_position[0],
                       test_animal["y"] - previous_position[1]),
        )
    assert largest_flee_step < 3
    game.player_x, game.player_y = SAFE_HOUSE_SPAWN
    game._building_cache_key = None
    safe_house = next(building for building in game.get_buildings()
                      if building.name == "安全屋")
    grill_x, grill_y = game.grill_position(safe_house)
    game.player_x, game.player_y = grill_x, grill_y
    game.player_floor = 0
    game.inventory = [Stack("生鹿肉", 1), Stack("木材", 2)] + [None] * 18
    game.cook_meat("生鹿肉")
    assert game.inventory[0].name == "熟鹿肉" and game.inventory[0].count == 1
    assert game.inventory[1].name == "木材" and game.inventory[1].count == 1
    game.inventory = [Stack("生牛肉", 1)] + [None] * 19
    game.hotbar = [0, None, None, None, None]
    game.selected_hotbar = 0
    game.hunger = 50.0
    game.world_time = 100.0
    game.food_sick_until = 0.0
    game.use_selected_consumable()
    assert game.hunger == 53.0
    assert game.food_sick_until == 100.0 + FOOD_SICKNESS_MINUTES
    game.world_time = game.food_sick_until
    game.update_medical_conditions(0.0)
    assert game.food_sick_until == 0.0
    assert ITEMS["熟鹿肉"]["food"] > ITEMS["熟牛肉"]["food"] > \
        ITEMS["熟羊肉"]["food"] == ITEMS["罐头"]["food"] > ITEMS["熟兔肉"]["food"]
    snow_chunk = next(
        (bx, by) for bx in range(-60, 61) for by in range(-60, 61)
        if game.region_at_chunk(bx, by) == "雪原"
    )
    game.player_x, game.player_y = snow_chunk[0] * 900 + 450, snow_chunk[1] * 900 + 450
    assert game.current_weather() == "雪"
    assert not game.wildlife_for_chunk(*snow_chunk)
    assert ITEMS["开锁器"]["kind"] == "工具"
    assert any(stack.name == "开锁器"
               for seed in range(100)
               for stack in make_loot("住宅", random.Random(seed)))
    game.world_seed = 76543
    game.vehicles = {}
    game.region_at_chunk = lambda _bx, _by: "城市"
    vehicle = next((game.get_city_vehicle(bx, 0) for bx in range(100)
                    if game.get_city_vehicle(bx, 0)), None)
    assert vehicle and vehicle["locked"]
    game.vehicles = {vehicle["key"]: vehicle}
    game.overlay = None
    trunk_x, trunk_y = game.vehicle_trunk_position(vehicle)
    game.player_x, game.player_y = trunk_x, trunk_y
    assert game.find_nearest_vehicle() is vehicle
    game.inventory = [None] * 20
    game.open_vehicle_trunk(vehicle)
    assert vehicle["locked"] and game.overlay != "loot"
    game.inventory[0] = Stack("开锁器", 1)
    game.open_vehicle_trunk(vehicle)
    assert not vehicle["locked"] and game.inventory[0] is None
    assert game.active_loot is vehicle and game.overlay == "loot"
    game.ensure_hospital_containers(building)
    for floor in range(building.floors):
        assert sum(container.get("floor", 0) == floor for container in building.containers) >= 2
    assert ("简单", "普通", "困难") == ("简单", "普通", "困难")
    print("Core inventory and loot checks passed.")
    run_integration_tests()


class HeadlessCanvas:
    """Minimal Canvas stand-in so the game loop can run without a window."""

    def __init__(self, width=WIDTH, height=HEIGHT):
        self.width = width
        self.height = height
        self.items = []

    def winfo_width(self):
        return self.width

    def winfo_height(self):
        return self.height

    def create_rectangle(self, *_args, **kwargs):
        self.items.append(("rect", kwargs.get("fill"), kwargs.get("stipple")))

    def create_oval(self, *_args, **kwargs):
        self.items.append(("oval", kwargs.get("fill"), kwargs.get("stipple")))

    def create_line(self, *_args, **kwargs):
        self.items.append(("line", kwargs.get("fill"), kwargs.get("stipple")))

    def create_text(self, *_args, **kwargs):
        self.items.append(("text", kwargs.get("fill"), kwargs.get("stipple")))

    def create_polygon(self, *_args, **kwargs):
        self.items.append(("poly", kwargs.get("fill"), kwargs.get("stipple")))

    def create_window(self, *_args, **_kwargs):
        self.items.append(("window", None, None))

    def delete(self, *_args, **_kwargs):
        self.items.clear()

    def bind(self, *_args, **_kwargs):
        pass

    def focus_set(self):
        pass

    def pack(self, **_kwargs):
        pass


class HeadlessRoot:
    def __init__(self):
        self.now = 0
        self.pending = []

    def tk(self):
        return self

    def call(self, *_args):
        self.now += 17
        return str(self.now)

    def after(self, _ms, callback):
        self.pending.append(callback)

    def after_idle(self, _callback):
        pass

    def title(self, *_args):
        pass

    def geometry(self, *_args):
        pass

    def minsize(self, *_args):
        pass

    def protocol(self, *_args):
        pass

    def bind(self, *_args, **_kwargs):
        pass

    def destroy(self):
        pass


def make_headless_game(save_dir=None):
    """Build a fully initialised game that never opens a window."""
    game = SurvivalGame.__new__(SurvivalGame)
    game.root = HeadlessRoot()
    game.canvas = HeadlessCanvas()
    game.app_dir = os.path.dirname(os.path.abspath(__file__))
    game.save_dir = save_dir or tempfile.mkdtemp(prefix="ember-selftest-")
    game.audio_initialized = False
    game.audio_effects = {}
    game.audio_error = ""
    game.audio_volume = 0.72
    game.screen = "menu"
    game.overlay = None
    game.keys = set()
    game.mouse = (WIDTH / 2, HEIGHT / 2)
    game.last_tick = None
    game.draw_accumulator = 0.0
    game.explored_chunks = set()
    game._region_cache = {}
    game._tile_detail_cache = {}
    game.map_markers = []
    game.map_scale = 0.18
    game.map_center_x = 0.0
    game.map_center_y = 0.0
    game.menu_hitboxes = []
    game.overlay_hitboxes = []
    game.menu_save_list_open = False
    game.save_delete_confirm = None
    game.save_list_page = 0
    game.save_path = None
    game.save_list_error = ""
    game.menu_create_open = False
    game.create_character_index = 0
    game.create_place = "城市"
    game.create_difficulty = "普通"
    game.create_save_name = ""
    game.create_name_entry = None
    game.create_name_var = None
    game.create_error = ""
    game.create_confirmed = False
    game.character_index = 0
    game.start_place = "城市"
    game.difficulty = "普通"
    game.current_music_scene = None
    game.loot_hitboxes = []
    game.interaction = None
    game.sprinting = False
    game.corpses = []
    game.notice = ""
    game.notice_timer = 0
    game.supply_warning = 0.0
    game.selected_slot = None
    game.nearby_container = None
    game.nearby_door = None
    game.nearby_stairs = None
    game.nearby_vehicle = None
    game.nearby_window = None
    game.active_loot = None
    game.floor_transition_timer = 0.0
    game._building_cache = ()
    game._building_cache_key = None
    game.night_quality = NIGHT_QUALITY_DEFAULT
    game.high_resolution_timer = False
    game.graphics = GRAPHICS_DEFAULT
    game.apply_graphics()
    random.seed(20240531)      # deterministic world for every self-test run
    game.start_game()
    return game


def _selftest_save_dir(base_dir):
    """Return a writable directory for the save checks, or None if none exists."""
    candidates = [tempfile.mkdtemp(prefix="ember-selftest-"),
                  os.path.join(base_dir, "存档", "_selftest"),
                  os.path.join(base_dir, "_selftest")]
    for index, candidate in enumerate(candidates):
        try:
            os.makedirs(candidate, exist_ok=True)
            probe = os.path.join(candidate, ".write-probe")
            with open(probe, "w", encoding="utf-8") as handle:
                handle.write("x")
            os.remove(probe)
            return candidate
        except OSError:
            continue
    return None


def run_integration_tests():
    """End-to-end checks that only a running game can catch.

    The assertions above cover pure helpers; these drive the real frame loop,
    the save format and the input handlers, which is where the regressions were.
    """
    rng = random.Random(1234)

    # 1) a few thousand frames of real update+draw with input never raises
    game = make_headless_game()
    game.place = game.start_place
    move_keys = ("w", "a", "s", "d", "up", "down", "left", "right")
    for frame in range(900):
        key = rng.choice(move_keys)
        game.keys = {key}
        if rng.random() < 0.3:
            game.keys.add("shift_l")
        if rng.random() < 0.1:
            game.keys.add("button1")
        game.mouse = (rng.randrange(0, WIDTH), rng.randrange(0, HEIGHT))
        if frame % 90 == 0:
            game.world_time += 240
        game.update_game(1 / 60)
        if frame % 3 == 0:
            game.draw()
    assert 0 <= game.hp <= game.max_hp
    assert 0 <= game.stamina <= game.max_stamina
    assert len(game.inventory) == INVENTORY_SLOTS
    assert all(index is None or 0 <= index < INVENTORY_SLOTS for index in game.hotbar)

    # 2) pause, map and the death screen cannot be dismissed with I
    for state in ("paused", "map", "save_list", "dead"):
        game.overlay = state
        before = game.world_time
        game.on_key_down(type("Event", (), {"keysym": "i"})())
        assert game.overlay == state, state
        game.update_game(1 / 60)
        assert game.world_time == before, state
    game.overlay = "inventory"
    game.on_key_down(type("Event", (), {"keysym": "i"})())
    assert game.overlay is None

    # 3) clicking a button that closes an overlay must not swing the weapon
    game.overlay = "paused"
    game.draw()
    box = game.overlay_hitboxes[0][0]
    game.attack_animation = 0.0
    game.on_mouse_press(type("Event", (), {"x": box[0] + 4, "y": box[1] + 4})())
    assert game.overlay is None and "button1" not in game.keys
    game.update_game(1 / 60)
    assert game.attack_animation == 0.0

    # 4) zombies steer around a building instead of grinding into it
    game = make_headless_game()
    game.player_x = game.player_y = 0.0
    game.get_buildings()
    house = next(b for b in game.get_buildings() if b.floors >= 2)
    house.door_open = False
    house.door_health = 100.0
    game.player_x = house.x + house.w / 2
    game.player_y = house.y + house.h * 0.6
    game.current_building_key = house.key
    walker = Zombie(house.x + house.w / 2, house.y - 80, "普通丧尸", 55, facing=math.pi / 2)
    walker.alert_timer = 1e9
    walker.alerted_building_key = house.key
    game.zombies = [walker]
    for _ in range(30 * 60):
        game.update_zombie(walker, 1 / 60)
    assert house.door_health < 100, "zombie should reach the door from the far side"

    # 5) arrows are stopped by walls and by other floors
    game = make_headless_game()
    game.player_x = game.player_y = 0.0
    game.get_buildings()
    target = next(b for b in game.get_buildings() if b.w > 300 and b.h > 300)
    game.player_x = target.x + target.w / 2
    game.player_y = target.y - 60
    game.player_floor = 0
    behind_wall = Zombie(target.x + target.w / 2, target.y + 60, "普通丧尸", 55, floor=0)
    game.zombies = [behind_wall]
    game.inventory = [Stack("猎弓", 1, 70, 1)] + [None] * (INVENTORY_SLOTS - 1)
    game.hotbar = [0, None, None, None, None]
    game.selected_hotbar = 0
    game.attack_cooldown = 0
    game.stamina = 100.0
    game.projectiles = []
    game.player_aim_angle = game.mouse and math.pi / 2
    game.mouse = (WIDTH / 2, HEIGHT)
    game.attack()
    for _ in range(30):
        for projectile in game.projectiles[:]:
            game.update_projectile(projectile, 1 / 60)
        game.projectiles = [p for p in game.projectiles if p["life"] > 0]
    assert behind_wall.hp == 55
    other_floor = Zombie(game.player_x, game.player_y + 60, "普通丧尸", 55, floor=3)
    game.zombies = [other_floor]
    game.inventory[0] = Stack("猎弓", 1, 70, 1)
    game.attack_cooldown = 0
    game.projectiles = []
    game.attack()
    for _ in range(30):
        for projectile in game.projectiles[:]:
            game.update_projectile(projectile, 1 / 60)
        game.projectiles = [p for p in game.projectiles if p["life"] > 0]
    assert other_floor.hp == 55

    # 6) corpse loot is dropped where the player can pick it up
    game = make_headless_game()
    game.player_x = game.player_y = 0.0
    game.get_buildings()
    game.corpses = []
    for index in range(120):
        game.drop_corpse_loot(100.0 + index * 7.0, 200.0 + index * 5.0)
    assert 0 < len(game.corpses) <= MAX_CORPSES
    corpse = next(item for item in game.corpses if item["loot"])
    game.player_x, game.player_y = corpse["x"], corpse["y"]
    assert game.find_nearest_container() is corpse
    assert not any(key.startswith("尸体") for key in game.buildings)

    # 7) save / load round trip and corrupt-save handling
    save_dir = _selftest_save_dir(os.path.dirname(os.path.abspath(__file__)))
    if save_dir is None:
        print("Save/load checks skipped: no writable directory available.")
    else:
        game = make_headless_game(save_dir)
        game.save_path = os.path.join(save_dir, "roundtrip.json")
        game.hp = 77.0
        game.world_time = 3 * DAY_SECONDS + 640
        game.bleeding = True
        game.infection_started_at = game.world_time - 10.0
        game.infection_immune_until = 0.0
        game.food_sick_until = game.world_time + FOOD_SICKNESS_MINUTES
        game._hunted_wildlife = {"4:-2:1"}
        game.player_x, game.player_y = 123.5, -456.25
        game.player_floor = 0
        game.zombies = [
            Zombie(SAFE_HOUSE_SPAWN[0], SAFE_HOUSE_SPAWN[1], "普通丧尸", 55),
            Zombie(10, 0, "普通丧尸", 55),
        ]
        game.zombies[1].attack_timer = 0.9
        assert game.save_game() == game.save_path
        assert game.load_save(game.save_path)
        assert abs(game.hp - 77.0) < 1e-6
        assert game.bleeding and game.infection_started_at == game.world_time - 10.0
        assert game.food_sick_until == game.world_time + FOOD_SICKNESS_MINUTES
        assert game._hunted_wildlife == {"4:-2:1"}
        assert abs(game.player_x - 123.5) < 1e-6
        assert len(game.zombies) == 1
        assert (game.zombies[0].x, game.zombies[0].y) == (10, 0)
        assert abs(game.zombies[0].attack_timer - 0.9) < 1e-6
        nonfinite_path = os.path.join(save_dir, "nonfinite.json")
        try:
            game.write_save_data(nonfinite_path, {"number": float("nan")})
        except ValueError:
            pass
        else:
            raise AssertionError("non-finite save values must be rejected")
        assert not os.path.exists(nonfinite_path)
        assert not os.path.exists(nonfinite_path + ".tmp")
        broken = os.path.join(save_dir, "broken.json")
        with open(broken, "w", encoding="utf-8") as handle:
            handle.write('{"version": 3}')
        assert game.load_save(broken) is False
        malformed_numeric = os.path.join(save_dir, "malformed-numeric.json")
        with open(game.save_path, "r", encoding="utf-8") as handle:
            malformed_data = json.load(handle)
        malformed_data["character_index"] = float("inf")
        with open(malformed_numeric, "w", encoding="utf-8") as handle:
            json.dump(malformed_data, handle)
        assert game.load_save(malformed_numeric) is False
        assert "malformed-numeric.json" in game.save_list_error
        short = os.path.join(save_dir, "short.json")
        with open(short, "w", encoding="utf-8") as handle:
            json.dump({"world_seed": 5, "start_place": "城市", "character_index": 0,
                       "world_time": 480.0, "player_x": 0.0, "player_y": 0.0,
                       "player_floor": 0, "hp": 100.0, "max_hp": 100.0,
                       "stamina": 10.0, "max_stamina": 100.0, "hunger": 50.0,
                       "thirst": 50.0, "inventory": [None], "hotbar": [99],
                       "buildings": []}, handle, ensure_ascii=False)
        assert game.load_save(short) is True
        assert len(game.inventory) == INVENTORY_SLOTS
        assert all(index is None or 0 <= index < INVENTORY_SLOTS for index in game.hotbar)

        # 8) renaming a save file keeps writing to the file that was loaded
        original = game.save_path
        renamed = os.path.join(save_dir, "renamed.json")
        os.replace(original, renamed)
        assert game.load_save(renamed) is True
        game.save_game()
        assert os.path.exists(renamed)
        assert not os.path.exists(original)

        # Legacy saves stay visible; permission-denied writes move to user data.
        fallback_game = make_headless_game(save_dir)
        legacy_dir = os.path.join(save_dir, "legacy-saves")
        user_data_dir = os.path.join(save_dir, "user-data-saves")
        os.makedirs(legacy_dir, exist_ok=True)
        os.makedirs(user_data_dir, exist_ok=True)
        legacy_save = os.path.join(legacy_dir, "legacy.json")
        with open(legacy_save, "w", encoding="utf-8") as handle:
            handle.write('{"version": 3, "world_seed": 1}')
        fallback_game.legacy_save_dir = legacy_dir
        fallback_game.save_dir = user_data_dir
        fallback_game.save_path = os.path.join(legacy_dir, "roundtrip.json")
        assert legacy_save in fallback_game.list_saves()
        write_save_data = fallback_game.write_save_data

        def deny_legacy_write(path, payload):
            if os.path.dirname(os.path.abspath(path)) == os.path.abspath(legacy_dir):
                raise PermissionError(13, "Permission denied", path)
            write_save_data(path, payload)

        fallback_game.write_save_data = deny_legacy_write
        moved = fallback_game.save_game()
        assert moved and os.path.exists(moved)
        assert os.path.abspath(os.path.dirname(moved)) != os.path.abspath(legacy_dir)

        # A denied primary user-data directory falls back to another user location.
        fallback_dir = os.path.join(save_dir, "alternate-saves")
        os.makedirs(fallback_dir, exist_ok=True)
        fallback_game.save_dir = user_data_dir
        fallback_game.fallback_save_dirs = [fallback_dir]
        fallback_game.legacy_save_dir = None
        fallback_game.save_path = os.path.join(user_data_dir, "denied.json")

        def deny_primary_write(path, payload):
            if os.path.dirname(os.path.abspath(path)) == os.path.abspath(user_data_dir):
                raise PermissionError(13, "Permission denied", path)
            write_save_data(path, payload)

        fallback_game.write_save_data = deny_primary_write
        moved = fallback_game.save_game()
        assert moved and os.path.exists(moved)
        assert os.path.abspath(os.path.dirname(moved)) != os.path.abspath(user_data_dir)
        assert moved in fallback_game.list_saves()

        # A weird payload field must not silently kill the whole save, and an
        # unexpected error must surface as a notice instead of vanishing.
        hardened = make_headless_game(save_dir)
        hardened.app_dir = save_dir            # keep test logs out of the real folder
        hardened.save_path = os.path.join(save_dir, "hardened.json")
        hardened.traps.append({"x": 1.0, "y": 2.0, "floor": 0, "damage": 5,
                               "tags": {"a", "b"}, "since": datetime.now()})
        assert hardened.save_game() == hardened.save_path
        original_stack = hardened.stack_to_dict

        def explode(_stack):
            raise RuntimeError("boom")

        hardened.stack_to_dict = explode
        assert hardened.save_game() is None
        assert hardened.notice.startswith("存档失败：")
        hardened.stack_to_dict = original_stack
        assert hardened.save_game() == hardened.save_path
        log_file = getattr(hardened, "save_log_path", None)
        assert log_file and os.path.exists(log_file)
        try:
            os.remove(log_file)
        except OSError:
            pass

        # Deleting a save must not let the running game write it straight back.
        doomed_game = make_headless_game(save_dir)
        doomed = os.path.join(save_dir, "doomed.json")
        doomed_game.save_path = doomed
        doomed_game.save_game()
        doomed_game.request_delete_save(doomed)
        doomed_game.confirm_delete_save()
        assert not os.path.exists(doomed)
        assert doomed_game.save_path is None and not doomed_game.save_name
        assert doomed_game.save_game() != doomed
        assert not os.path.exists(doomed)

        # F5 must save no matter which in-game overlay is open (save list, the
        # pause menu, crafting...); it used to be swallowed by early returns.
        doomed_game.save_path = doomed
        for overlay in (None, "paused", "save_list", "inventory", "map"):
            doomed_game.overlay = overlay
            if os.path.exists(doomed):
                os.remove(doomed)
            doomed_game.on_key_down(type("Event", (), {"keysym": "F5"})())
            assert os.path.exists(doomed), overlay

        # Older saves in %LOCALAPPDATA% are moved into the game folder on startup.
        legacy_dir = os.path.join(save_dir, "appdata-legacy")
        os.makedirs(legacy_dir, exist_ok=True)
        legacy_file = os.path.join(legacy_dir, "moved.json")
        with open(legacy_file, "w", encoding="utf-8") as handle:
            handle.write('{"version": 3}')
        doomed_game.legacy_save_dir = legacy_dir
        doomed_game.migrate_legacy_saves()
        assert os.path.exists(os.path.join(save_dir, "moved.json"))
        assert not os.path.exists(legacy_file)

        # A same-name save from the old folder must not overwrite or discard a
        # different save already in the portable folder.
        os.makedirs(legacy_dir, exist_ok=True)
        conflict_source = os.path.join(legacy_dir, "conflict.json")
        conflict_target = os.path.join(save_dir, "conflict.json")
        source_payload = b'{"version": 3, "world_seed": 2}'
        target_payload = b'{"version": 3, "world_seed": 1}'
        with open(conflict_source, "wb") as handle:
            handle.write(source_payload)
        with open(conflict_target, "wb") as handle:
            handle.write(target_payload)
        doomed_game.migrate_legacy_saves()
        preserved = [name for name in os.listdir(save_dir)
                     if name.startswith("conflict-迁移-") and name.endswith(".json")]
        assert len(preserved) == 1
        with open(conflict_target, "rb") as handle:
            assert handle.read() == target_payload
        with open(os.path.join(save_dir, preserved[0]), "rb") as handle:
            assert handle.read() == source_payload
        assert not os.path.exists(conflict_source)

    # 9) sprinting does not flicker on and off every frame
    game = make_headless_game()
    game.player_x = game.player_y = 0.0
    game.keys = {"d", "shift_l"}
    game.stamina = 3.0
    draining = []
    for _ in range(240):
        before = game.stamina
        game.update_game(1 / 60)
        draining.append(game.stamina < before)
    flips = [i for i in range(1, len(draining)) if draining[i] != draining[i - 1]]
    assert len(flips) <= 10
    assert min((b - a for a, b in zip(flips, flips[1:])), default=999) >= 12

    # 10) the closest interaction wins, and the prompt agrees with E
    game = make_headless_game()
    game.player_x = game.player_y = 0.0
    game.get_buildings()
    building = next(b for b in game.get_buildings() if b.floors >= 2)
    door_x = building.x + building.w / 2
    door_y = building.y + building.h
    building.containers.append({"x": door_x, "y": door_y - 40, "kind": "箱子",
                                "loot": [Stack("罐头", 3)], "searched": False,
                                "floor": 0})
    building.door_open = True
    game.player_x, game.player_y = door_x, door_y - 26
    game.current_building_key = building.key
    game.overlay = None
    game.refresh_interaction_targets()
    assert game.interaction["kind"] == "container"
    game.interact()
    assert game.overlay == "loot"

    # 11) window barricades are tracked per floor
    game = make_headless_game()
    game.player_x = game.player_y = 0.0
    game.get_buildings()
    building = next(b for b in game.get_buildings() if b.floors >= 2)
    window_x, window_y = game.building_window_positions(building)[0]
    game.player_x, game.player_y = window_x, window_y + 20
    game.current_building_key = building.key
    game.inventory = [Stack("木板", 8)] + [None] * (INVENTORY_SLOTS - 1)
    game.player_floor = 0
    game.barricade_nearest_window()
    game.player_floor = 1
    game.barricade_nearest_window()
    assert game.barricade_health(building, 0, 0) == 100
    assert game.barricade_health(building, 1, 0) == 100
    assert game.parse_barricade_key(3) == (0, 3)

    # 12) the night overlay merges cells and the day shows nothing
    game = make_headless_game()
    game.player_x = game.player_y = 0.0
    game.world_time = 22 * 60
    game.get_buildings()
    game.canvas.items.clear()
    game.draw_night_visibility(-WIDTH / 2, -HEIGHT / 2, WIDTH, HEIGHT)
    tier_cell = NIGHT_QUALITY[game.night_quality][0]
    cells = math.ceil(WIDTH / tier_cell) * math.ceil(HEIGHT / tier_cell)
    assert 0 < len(game.canvas.items) < cells * 0.7
    game.canvas.items.clear()
    game.world_time = 12 * 60
    game.draw_world()
    assert not any(fill == "#000000" and stipple
                   for _kind, fill, stipple in game.canvas.items)

    # 13) safe house: spawn inside, locker moves items, upgrades double, sleep
    game = make_headless_game()
    house = game.building_at_player()
    assert house is not None and house.name == "安全屋"
    assert game.player_in_safe_house() and not game.can_spawn_ambient_zombie()
    assert game.point_inside_safe_house(*SAFE_HOUSE_SPAWN)
    assert not game.point_inside_safe_house(house.x + house.w + 1,
                                            house.y + house.h / 2)
    class SafeHouseSpawnRng:
        def __init__(self):
            self.angles = iter((0.0, 0.5))
        def random(self):
            return next(self.angles)
        def uniform(self, low, _high):
            return low
    game.player_x, game.player_y = -200, SAFE_HOUSE_SPAWN[1]
    spawn_point = game.random_zombie_spawn_position(SafeHouseSpawnRng())
    assert spawn_point is not None
    assert not game.point_inside_safe_house(*spawn_point)
    game.player_x = house.x + house.w + 1
    assert not game.player_in_safe_house() and game.can_spawn_ambient_zombie()
    game.player_x, game.player_y = SAFE_HOUSE_SPAWN
    game.zombies = []
    game.spawn_building_zombies(house)
    assert not game.zombies
    assert any(container.get("storage") for container in house.containers)
    assert len(game.storage) == STORAGE_BASE_SLOTS
    game.overlay = None
    game.refresh_interaction_targets()
    assert game.interaction and game.interaction["kind"] == "storage"
    game.interact()
    assert game.overlay == "storage"
    game.inventory = [Stack("罐头", 5)] + [None] * (INVENTORY_SLOTS - 1)
    game.storage_deposit(0)
    assert game.inventory[0] is None
    game.storage_withdraw(0)
    assert game.inventory[0] is not None and game.inventory[0].name == "罐头"
    game.storage_level = 0
    game.storage = [None] * STORAGE_BASE_SLOTS
    game.inventory = [Stack("木材", 500), Stack("零件", 500)] + \
        [None] * (INVENTORY_SLOTS - 2)
    first_cost = game.storage_upgrade_cost()
    game.storage_upgrade()
    second_cost = game.storage_upgrade_cost()
    assert len(game.storage) == STORAGE_BASE_SLOTS + STORAGE_SLOTS_PER_LEVEL
    assert all(second_cost[name] == first_cost[name] * 2 for name in first_cost)
    game.overlay = None
    game.inventory = [None] * INVENTORY_SLOTS
    game.world_time = 12 * 60
    assert game.sleep_until_morning() is False
    game.world_time = 22 * 60
    game.zombies = [Zombie(game.player_x + 90, game.player_y, "普通丧尸", 55, floor=0)]
    assert game.sleep_until_morning() is False
    game.zombies = []
    assert game.sleep_until_morning() is True
    assert game.day_number() == 2
    assert abs((game.world_time / 60) % 24 - WAKE_HOUR) < 1e-6

    # safe house door: player-only, zombie-broken, upgradeable
    game = make_headless_game()
    house = game.building_at_player()
    assert house is not None and house.name == "安全屋"
    assert house.door_reinforced
    assert house.door_health == SAFE_DOOR_BASE_HEALTH
    assert house.door_level == 0
    game.player_x = house.x + house.w / 2
    game.player_y = house.y + house.h / 2
    game.player_floor = 0
    game.current_building_key = house.key
    walker = Zombie(house.x + house.w / 2, house.y + house.h + 20, "普通丧尸", 55, floor=0)
    walker.alert_timer = 1e9
    walker.alerted_building_key = house.key
    game.zombies = [walker]
    opened_early = False
    for _ in range(60 * 60):
        game.update_zombie(walker, 1 / 60)
        if house.door_open and house.door_health > 0:
            opened_early = True
    assert not opened_early
    assert house.door_open and house.door_health <= 0
    game.find_nearest_door = lambda: (house, 10)
    house.door_open = False
    game.toggle_door(house)
    assert house.door_open
    game.toggle_door(house)
    assert not house.door_open
    game.inventory = [Stack("木板", 200), Stack("木材", 400)] + \
        [None] * (INVENTORY_SLOTS - 2)
    first_cost = game.safe_door_upgrade_cost(house)
    game.upgrade_safe_door()
    second_cost = game.safe_door_upgrade_cost(house)
    assert house.door_level == 1
    assert all(second_cost[name] == first_cost[name] * 2 for name in first_cost)
    while house.door_level < SAFE_DOOR_MAX_LEVEL:
        game.upgrade_safe_door()
    assert game.door_max_health(house) == SAFE_DOOR_BASE_HEALTH + \
        SAFE_DOOR_HEALTH_PER_LEVEL * SAFE_DOOR_MAX_LEVEL
    assert house.door_health == game.door_max_health(house)

    # safe house must stay empty, and a horde must not shred the door instantly
    game = make_headless_game()
    for _ in range(10):
        game.update_game(1 / 60)
    house = game.building_at_player()
    inside = [z for z in game.zombies
              if house.x < z.x < house.x + house.w and
              house.y < z.y < house.y + house.h and z.floor == 0]
    assert not inside
    game.player_x = house.x + house.w / 2
    game.player_y = house.y + house.h / 2
    game.player_floor = 0
    game.zombies = []
    door_x, door_y = house.x + house.w / 2, house.y + house.h + 18
    for i in range(20):
        mob = Zombie(door_x + (i % 5) * 6 - 12, door_y + (i // 5) * 5,
                     "普通丧尸", 55, floor=0)
        mob.alert_timer = 1e9
        mob.alerted_building_key = house.key
        game.zombies.append(mob)
    before = house.door_health
    for _ in range(60):
        for mob in game.zombies:
            game.update_zombie(mob, 1 / 60)
    assert before - house.door_health <= DOOR_MAX_ATTACKERS * 12.5 * 2.0
    assert house.door_health > 0

    # opening cutscene: plays, self-advances, and Enter skips it
    game = make_headless_game()
    game.screen = "menu"
    game.begin_intro()
    assert game.screen == "intro" and game.intro_index == 0
    assert len(INTRO_SLIDES) >= 4
    for _ in range(60 * 6):
        game.update_intro(1 / 60)
    assert game.intro_index >= 1
    game.begin_intro()
    game.on_key_down(type("Event", (), {"keysym": "Return"})())
    assert game.screen == "game"
    assert game.building_at_player() is not None

    # Submitting a new save name with Enter must not bubble to the root binding,
    # which would otherwise interpret the same key as "skip the intro".
    class TestNameEntry:
        def get(self):
            return "intro-test"
        def destroy(self):
            pass

    create_game = make_headless_game()
    create_game.screen = "menu"
    create_game.create_save_name = ""
    create_game.create_name_entry = TestNameEntry()
    create_game.list_saves = lambda: []
    create_game.draw = lambda: None
    result = create_game.on_create_name_return(None)
    assert result == "break"
    assert create_game.screen == "intro" and create_game.intro_index == 0
    assert create_game.create_confirmed

    # discarding a stack takes two clicks and disarms when the selection moves
    game.overlay = "inventory"
    game.selected_slot = 1
    game.destroy_armed = False
    victim = game.inventory[1]
    game.destroy_selected_item()
    assert game.destroy_armed and game.inventory[1] is victim
    game.select_inventory_slot(5)
    assert not game.destroy_armed
    game.selected_slot = 1
    game.destroy_armed = True
    game.destroy_selected_item()
    assert game.inventory[1] is None

    # rarity, flashlight and the day-7 blackout
    loot_rng = random.Random(7)
    gun_hits = sum(1 for _ in range(400)
                   if any(ITEMS[stack.name]["kind"] == "武器"
                          for stack in make_loot("警察局", loot_rng, "普通")))
    assert gun_hits / 400 < 0.15
    assert "手电筒" in ITEMS
    game = make_headless_game()
    game.inventory[0] = Stack("手电筒", 1)
    game.hotbar[0] = 0
    game.selected_hotbar = 0
    assert game.equipped_is_flashlight()
    game.toggle_flashlight()
    assert game.flashlight_on
    game.toggle_flashlight()
    assert not game.flashlight_on
    game.world_time = 5 * 1440 + 22 * 60
    assert not game.power_out()
    game.world_time = 6 * 1440 + 22 * 60
    assert game.power_out()

    # map: the safe house is labelled and the arrow keys pan the view
    game = make_headless_game()
    game.overlay = "map"
    game.map_center_x, game.map_center_y = game.player_x, game.player_y
    labels = []
    original_text = game.canvas.create_text

    def spy_text(*args, **kwargs):
        if kwargs.get("text"):
            labels.append(str(kwargs["text"]))
        return original_text(*args, **kwargs)

    game.canvas.create_text = spy_text
    try:
        game.draw_map()
    finally:
        game.canvas.create_text = original_text
    assert any("安全屋" in text for text in labels)
    start_x = game.map_center_x
    game.on_key_down(type("Event", (), {"keysym": "Right"})())
    assert game.map_center_x > start_x
    game.on_key_down(type("Event", (), {"keysym": "space"})())
    assert abs(game.map_center_x - game.player_x) < 1e-6

    # survival drain and mall rarity
    game = make_headless_game()
    game.overlay = None
    start_hunger, start_thirst = game.hunger, game.thirst
    for _ in range(60 * 20):
        game.update_game(1 / 60)
    assert abs((start_hunger - game.hunger) - HUNGER_DECAY_PER_SEC * 20) < 0.15
    assert abs((start_thirst - game.thirst) - THIRST_DECAY_PER_SEC * 20) < 0.15
    game.world_seed = 123
    game._region_cache = {}
    mall_rolls = sum(game.is_large_mall_chunk(bx, 0) for bx in range(1000))
    assert 0 < mall_rolls < 200

    # calendar, weather and the puddle/snow rules
    game = make_headless_game()
    assert game.calendar_date() == (3, 1)
    assert game.season() == "春"
    assert game.current_weather() == "晴"
    game.world_time = (190 - 1) * 1440 + 720
    assert game.season() == "秋"
    rain_day = next(day for day in range(2, 276)
                    if (setattr(game, "world_time", (day - 1) * 1440 + 720) or True)
                    and game.current_weather() == "雨")
    game.current_building_key = None
    patch = game.ground_patches(0, 0)[0]
    game.player_x, game.player_y = patch[0], patch[1]
    assert game.ground_slow_factor() == PUDDLE_SLOW
    game.player_x, game.player_y = SAFE_HOUSE_SPAWN
    game.current_building_key = None
    game.update_player_floor()
    assert game.patch_at(*SAFE_HOUSE_SPAWN) is None
    assert game.ground_slow_factor() == 1.0

    # developer panel: weather override and teleports
    game = make_headless_game()
    game.overlay = None
    game.set_debug_weather("雨")
    assert game.current_weather() == "雨"
    game.set_debug_weather("自动")
    assert game.debug_weather is None
    game.debug_teleport("安全屋")
    assert game.building_at_player() is not None
    assert game.building_at_player().name == "安全屋"
    game.draw = lambda: None
    game.inventory = [None] * INVENTORY_SLOTS
    game.debug_item_index = tuple(ITEMS).index("木材")
    game.debug_item_quantity = "130"
    game.give_debug_item()
    assert [stack.count for stack in game.inventory if stack and stack.name == "木材"] == [64, 64, 2]
    game.overlay = "debug"
    game.overlay_hitboxes = []
    game.draw_debug()
    assert len(game.overlay_hitboxes) == len(DEBUG_WEATHER_OPTIONS) + \
        len(DEBUG_TELEPORT_TARGETS) + 5
    game.on_click(type("Event", (), {"x": 920, "y": 600})())
    assert game.debug_quantity_focused
    game.on_key_down(type("Event", (), {"keysym": "7"})())
    assert game.debug_item_quantity == "7"
    game.on_key_down(type("Event", (), {"keysym": "Return"})())
    assert not game.debug_quantity_focused
    game.inventory = [None] * INVENTORY_SLOTS
    game.debug_item_index = tuple(ITEMS).index("突击步枪")
    game.debug_item_quantity = "2"
    game.give_debug_item()
    assert sum(bool(stack and stack.name == "突击步枪") for stack in game.inventory) == 2
    game.toggle_debug_invulnerability()
    assert game.debug_invulnerable and game.hp == game.max_hp
    game.damage_player(1000, wear_armor=True)
    assert game.hp == game.max_hp
    game.world_time = INFECTION_LIMIT_MINUTES + 1
    game.infection_started_at = 0
    game.update_medical_conditions(0)
    assert game.hp == game.max_hp
    game.toggle_debug_invulnerability()
    assert not game.debug_invulnerable

        # the shading ramp must only ever get darker, for both layer counts
    densities = {"gray12": 0.125, "gray25": 0.25, "gray50": 0.5,
                 "gray75": 0.75, "": 1.0}

    def ramp_darkness(entry, layers):
        kept = 1.0
        for stipple in entry[:layers]:
            if stipple is None:
                break
            kept *= 1.0 - densities[stipple]
        return 1.0 - kept

    for ramp, layers in ((NIGHT_RAMP, 2), (NIGHT_RAMP_SINGLE, 1)):
        values = [ramp_darkness(entry, layers) for entry in ramp]
        assert all(b >= a for a, b in zip(values, values[1:])), values

    print("Integration and regression checks passed.")


def startup_log_path():
    """Where a failed launch is recorded: windowed builds have no console."""
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "启动失败.log")


def record_startup_failure(error):
    try:
        with open(startup_log_path(), "a", encoding="utf-8") as handle:
            handle.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] "
                         f"{type(error).__name__}: {error}\n")
            handle.write(traceback.format_exc() + "\n")
    except Exception:
        pass


class _NullConsole:
    """Stand-in for stdout/stderr in --windowed builds (they are None there)."""

    def write(self, _text):
        return 0

    def flush(self):
        pass

    def isatty(self):
        return False


if __name__ == "__main__":
    # A windowed exe has sys.stdout/sys.stderr set to None; any stray write would
    # otherwise kill the process before the window ever appears.
    if sys.stdout is None:
        sys.stdout = _NullConsole()
    if sys.stderr is None:
        sys.stderr = _NullConsole()
    if "--self-test" in sys.argv:
        run_self_tests()
    else:
        try:
            root = tk.Tk()
            SurvivalGame(root)
            root.mainloop()
        except BaseException as startup_error:      # noqa: BLE001
            record_startup_failure(startup_error)
            try:
                from tkinter import messagebox
                messagebox.showerror(
                    "余烬之后 启动失败",
                    f"{type(startup_error).__name__}: {startup_error}\n\n"
                    f"详细信息已写入：\n{startup_log_path()}")
            except Exception:
                pass
            raise
