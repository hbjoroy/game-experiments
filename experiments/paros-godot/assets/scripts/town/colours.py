"""What colour the town's surfaces are on average (linear), wherever their texture comes from. The
materials bend the scans towards these (make_materials.py) and the light is baked with them
(blender_light.py), so what the light bounced off is what you see."""

GROUND = {
    "asphalt": (0.165, 0.160, 0.150), "concrete": (0.30, 0.285, 0.25), "quay": (0.36, 0.34, 0.30), "crazy": (0.40, 0.375, 0.315),
    "tiles": (0.38, 0.29, 0.22), "dirt": (0.27, 0.195, 0.125), "gravel": (0.34, 0.29, 0.22), "dry_grass": (0.31, 0.25, 0.135), "concrete_old": (0.27, 0.255, 0.22),
}  # fmt: skip
WHITE = (0.76, 0.75, 0.72)
# By palette index, as WALLS in houses.py.
WALLS = {
    0: WHITE, 1: (0.74, 0.70, 0.62), 2: (0.62, 0.61, 0.58), 3: (0.70, 0.61, 0.45), 4: (0.60, 0.48, 0.34), 5: (0.55, 0.33, 0.14), 6: (0.58, 0.36, 0.28),
    7: (0.36, 0.34, 0.31), 8: (0.42, 0.42, 0.42), 9: (0.10, 0.22, 0.42), 10: (0.42, 0.37, 0.30),
}  # fmt: skip
PLAIN = {
    "TownMarble": (0.62, 0.60, 0.56), "TownTiles": (0.42, 0.33, 0.26), "TownKerb": (0.42, 0.40, 0.355), "TownReed": (0.36, 0.27, 0.16),
    "TownFabric": (0.60, 0.58, 0.52), "TownWood": (0.25, 0.18, 0.12), "TownQuayWall": (0.32, 0.30, 0.26), "TownLine": (0.60, 0.60, 0.58),
    "TownSoil": (0.15, 0.10, 0.065), "TownSign": (0.50, 0.50, 0.50), "TownStone": (0.36, 0.32, 0.26), "TownRock": (0.40, 0.375, 0.325),
}  # fmt: skip
