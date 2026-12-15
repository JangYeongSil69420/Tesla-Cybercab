
# ============================================================
# TESLA CYBERCAB - GTA SAN ANDREAS CLASSIC PC
# Procedural vehicle model and Mod Loader package generator
#
# Replacement: Infernus
# Vehicle ID: 411
# Requirements: Python 3.9+
# External dependencies: None
#
# Experimental RenderWare exporter - requires in-game testing.
# ============================================================

import math
import struct
import zipfile
from pathlib import Path
from collections import defaultdict


# ============================================================
# CONFIGURATION
# ============================================================

OUTPUT = Path(__file__).resolve().parent / "Cybercab_Build"
MOD_FOLDER = OUTPUT / "Tesla Cybercab"

VEHICLE = "infernus"
RW_VERSION = 0x1803FFFF

WHEEL_RADIUS = 0.355
WHEEL_WIDTH = 0.245
WHEEL_X = 0.875
WHEEL_FRONT = 1.455
WHEEL_REAR = -1.455
WHEEL_Z = -0.315

SEGMENTS = 40

# Champagne gold body
GOLD = (211, 178, 120, 255)
GOLD_LIGHT = (236, 207, 154, 255)
GOLD_DARK = (160, 127, 78, 255)

BLACK = (13, 15, 18, 255)
TRIM = (30, 32, 35, 255)
GLASS = (23, 35, 43, 255)
GLASS_LIGHT = (39, 53, 61, 255)

RUBBER = (23, 23, 25, 255)
TIRE_SIDE = (35, 35, 37, 255)

WHITE_LED = (235, 248, 255, 255)
RED_LED = (255, 27, 32, 255)

SILVER = (170, 174, 178, 255)
INTERIOR = (39, 40, 43, 255)
SEAT = (188, 173, 146, 255)
SCREEN = (65, 139, 176, 255)


# ============================================================
# BINARY UTILITIES
# ============================================================

def pack(fmt, *values):
    return struct.pack("<" + fmt, *values)


def rw_chunk(chunk_id, data):
    return pack("III", chunk_id, len(data), RW_VERSION) + data


def rw_struct(data):
    return rw_chunk(0x01, data)


def rw_extension(data=b""):
    return rw_chunk(0x03, data)


def rw_string(text):
    data = text.encode("ascii") + b"\0"
    data += b"\0" * ((-len(data)) % 4)
    return rw_chunk(0x02, data)


def fixed_string(text, length):
    return text.encode("ascii")[:length - 1].ljust(length, b"\0")


# ============================================================
# VECTOR MATHEMATICS
# ============================================================

def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def mul(a, amount):
    return tuple(x * amount for x in a)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def length(v):
    return math.sqrt(dot(v, v))


def normalize(v):
    size = length(v)

    if size < 0.000001:
        return (0.0, 0.0, 1.0)

    return mul(v, 1.0 / size)


def interpolate(a, b, t):
    return a + (b - a) * t


def average(points):
    count = len(points)

    return tuple(
        sum(p[i] for p in points) / count
        for i in range(3)
    )


# ============================================================
# MESH BUILDER
# ============================================================

class Mesh:

    def __init__(self, name):
        self.name = name
        self.vertices = []
        self.normals = []
        self.uvs = []
        self.faces = []
        self.materials = []

    def material(self, color):

        if color not in self.materials:
            self.materials.append(color)

        return self.materials.index(color)

    def triangle(self, a, b, c, color, desired=None):

        normal = cross(sub(b, a), sub(c, a))

        if length(normal) < 0.0000001:
            return

        if desired is not None and dot(normal, desired) < 0:
            b, c = c, b
            normal = mul(normal, -1)

        normal = normalize(normal)

        index = len(self.vertices)

        self.vertices.extend((a, b, c))
        self.normals.extend((normal, normal, normal))

        self.uvs.extend((
            (0.0, 0.0),
            (1.0, 0.0),
            (1.0, 1.0),
        ))

        self.faces.append((
            index,
            index + 1,
            index + 2,
            self.material(color),
        ))

    def quad(self, a, b, c, d, color, desired=None):
        self.triangle(a, b, c, color, desired)
        self.triangle(a, c, d, color, desired)

    def box(self, center, size, color):

        x, y, z = center

        w = size[0] / 2
        d = size[1] / 2
        h = size[2] / 2

        points = [
            (x-w, y-d, z-h),
            (x+w, y-d, z-h),
            (x+w, y+d, z-h),
            (x-w, y+d, z-h),
            (x-w, y-d, z+h),
            (x+w, y-d, z+h),
            (x+w, y+d, z+h),
            (x-w, y+d, z+h),
        ]

        faces = [
            (0, 1, 2, 3, (0, 0, -1)),
            (4, 5, 6, 7, (0, 0, 1)),
            (0, 1, 5, 4, (0, -1, 0)),
            (2, 3, 7, 6, (0, 1, 0)),
            (1, 2, 6, 5, (1, 0, 0)),
            (3, 0, 4, 7, (-1, 0, 0)),
        ]

        for a, b, c, d, direction in faces:
            self.quad(
                points[a],
                points[b],
                points[c],
                points[d],
                color,
                direction,
            )

    def localize(self, origin):
        self.vertices = [
            sub(vertex, origin)
            for vertex in self.vertices
        ]


# ============================================================
# CYBERCAB BODY PROFILE
#
# Y position
# Half width
# Shoulder height
# Roof height
# Roof half width
# ============================================================

PROFILE = [
    (-2.30, 0.740, 0.100, 0.150, 0.690),
    (-2.26, 0.865, 0.170, 0.220, 0.790),
    (-2.13, 0.950, 0.220, 0.305, 0.840),
    (-1.90, 0.986, 0.245, 0.395, 0.850),
    (-1.60, 1.000, 0.255, 0.520, 0.830),
    (-1.25, 0.997, 0.270, 0.655, 0.790),
    (-0.90, 0.986, 0.275, 0.770, 0.755),
    (-0.48, 0.977, 0.280, 0.858, 0.735),
    (-0.10, 0.973, 0.280, 0.890, 0.725),
    ( 0.25, 0.975, 0.275, 0.862, 0.730),
    ( 0.55, 0.978, 0.265, 0.785, 0.750),
    ( 0.85, 0.985, 0.250, 0.655, 0.780),
    ( 1.15, 0.994, 0.230, 0.505, 0.820),
    ( 1.45, 1.000, 0.195, 0.365, 0.860),
    ( 1.75, 0.983, 0.160, 0.260, 0.880),
    ( 2.00, 0.945, 0.115, 0.175, 0.865),
    ( 2.20, 0.865, 0.070, 0.105, 0.800),
    ( 2.30, 0.750, 0.025, 0.055, 0.715),
]


def profile(y):

    if y <= PROFILE[0][0]:
        return PROFILE[0][1:]

    if y >= PROFILE[-1][0]:
        return PROFILE[-1][1:]

    for a, b in zip(PROFILE, PROFILE[1:]):

        if a[0] <= y <= b[0]:

            t = (y - a[0]) / (b[0] - a[0])

            return tuple(
                interpolate(a[i], b[i], t)
                for i in range(1, 5)
            )


def arch_height(y):

    bottom = -0.475
    radius = 0.407

    for wheel_y in (WHEEL_FRONT, WHEEL_REAR):

        distance = abs(y - wheel_y)

        if distance < radius:
            height = WHEEL_Z + math.sqrt(
                radius * radius - distance * distance
            )

            bottom = max(bottom, height)

    return bottom


def body_stations():

    values = set(row[0] for row in PROFILE)

    values.update([
        -1.82,
        -1.05,
        -0.93,
        -0.88,
        0.0,
        0.90,
        0.96,
        1.05,
        1.58,
    ])

    for wheel_y in (WHEEL_FRONT, WHEEL_REAR):

        for i in range(25):
            angle = math.pi * i / 24

            values.add(
                wheel_y + 0.407 * math.cos(angle)
            )

    return sorted(values)


# ============================================================
# BODY AND DOOR CONSTRUCTION
# ============================================================

body = Mesh("chassis")

door_left = Mesh("door_lf_ok")
door_right = Mesh("door_rf_ok")

stations = body_stations()


def build_body():

    for y1, y2 in zip(stations, stations[1:]):

        w1, b1, h1, r1 = profile(y1)
        w2, b2, h2, r2 = profile(y2)

        low1 = arch_height(y1)
        low2 = arch_height(y2)

        middle_y = (y1 + y2) / 2

        for side in (-1, 1):

            outward = (side, 0, 0)

            is_door = -0.88 <= middle_y <= 0.90

            if is_door:
                panel = door_left if side == -1 else door_right
            else:
                panel = body

            # Main gold side panel

            panel.quad(
                (side * (w1 - 0.055), y1, low1),
                (side * (w2 - 0.055), y2, low2),
                (side * w2, y2, b2 - 0.105),
                (side * w1, y1, b1 - 0.105),
                GOLD,
                outward,
            )

            # Upper shoulder crease

            panel.quad(
                (side * w1, y1, b1 - 0.105),
                (side * w2, y2, b2 - 0.105),
                (side * (w2 - 0.035), y2, b2),
                (side * (w1 - 0.035), y1, b1),
                GOLD_LIGHT,
                outward,
            )

            # Lower rocker / wheel arch trim

            panel.quad(
                (side * (w1 - 0.055), y1, low1),
                (side * (w2 - 0.055), y2, low2),
                (side * (w2 - 0.135), y2, low2 - 0.022),
                (side * (w1 - 0.135), y1, low1 - 0.022),
                BLACK,
                outward,
            )

            # Door and side glass

            if -1.82 < middle_y < 1.58:
                glass_material = GLASS
                glass_mesh = panel
            else:
                glass_material = GOLD
                glass_mesh = body

            glass_mesh.quad(
                (side * (w1 - 0.035), y1, b1),
                (side * (w2 - 0.035), y2, b2),
                (side * r2, y2, h2 - 0.018),
                (side * r1, y1, h1 - 0.018),
                glass_material,
                (side, 0, 0.35),
            )

            # Gold roof frame

            body.quad(
                (side * r1, y1, h1 - 0.018),
                (side * r2, y2, h2 - 0.018),
                (side * (r2 - 0.055), y2, h2),
                (side * (r1 - 0.055), y1, h1),
                GOLD_LIGHT,
                (side * 0.4, 0, 1),
            )

        # Panoramic glass roof and windshield

        if -1.82 <= middle_y <= 1.58:
            roof_material = GLASS
        else:
            roof_material = GOLD

        for side in (-1, 1):

            body.quad(
                (0, y1, h1 + 0.027),
                (side * (r1 - 0.055), y1, h1),
                (side * (r2 - 0.055), y2, h2),
                (0, y2, h2 + 0.027),
                roof_material,
                (0, 0, 1),
            )

        # Underside

        body.quad(
            (-0.735, y1, -0.47),
            (0.735, y1, -0.47),
            (0.735, y2, -0.47),
            (-0.735, y2, -0.47),
            BLACK,
            (0, 0, -1),
        )

    # Front and rear end surfaces

    for y, direction in ((2.30, 1), (-2.30, -1)):

        w, b, h, r = profile(y)

        outline = [
            (-w + 0.055, y, -0.475),
            (w - 0.055, y, -0.475),
            (w, y, b - 0.105),
            (w - 0.035, y, b),
            (r, y, h - 0.018),
            (r - 0.055, y, h),
            (0, y, h + 0.027),
            (-r + 0.055, y, h),
            (-r, y, h - 0.018),
            (-w + 0.035, y, b),
            (-w, y, b - 0.105),
        ]

        center = average(outline)

        for i in range(len(outline)):

            a = outline[i]
            b = outline[(i + 1) % len(outline)]

            body.triangle(
                center,
                a,
                b,
                GOLD,
                (0, direction, 0),
            )


# ============================================================
# EXTERIOR DETAILS
# ============================================================

def build_exterior():

    # Front light housing

    body.box(
        (0, 2.303, 0.005),
        (1.480, 0.038, 0.089),
        BLACK,
    )

    # Front white LED bar

    body.box(
        (0, 2.326, 0.012),
        (1.435, 0.018, 0.037),
        WHITE_LED,
    )

    # Front lower intake

    body.box(
        (0, 2.305, -0.335),
        (1.285, 0.045, 0.115),
        BLACK,
    )

    # Front splitter

    body.box(
        (0, 2.287, -0.456),
        (1.510, 0.115, 0.048),
        TRIM,
    )

    # Rear LED housing

    body.box(
        (0, -2.305, 0.095),
        (1.495, 0.045, 0.092),
        BLACK,
    )

    # Full-width rear red LED bar

    body.box(
        (0, -2.333, 0.100),
        (1.450, 0.018, 0.042),
        RED_LED,
    )

    # Rear diffuser

    body.box(
        (0, -2.278, -0.388),
        (1.495, 0.130, 0.135),
        BLACK,
    )

    # Rear license plate recess

    body.box(
        (0, -2.316, -0.174),
        (0.475, 0.027, 0.158),
        TRIM,
    )

    body.box(
        (0, -2.333, -0.174),
        (0.405, 0.012, 0.113),
        SILVER,
    )

    # Diffuser fins

    for x in (-0.51, -0.255, 0, 0.255, 0.51):

        body.box(
            (x, -2.319, -0.428),
            (0.025, 0.130, 0.115),
            TRIM,
        )

    # Side rocker panels

    for side in (-1, 1):

        body.box(
            (side * 0.910, 0, -0.469),
            (0.085, 1.960, 0.074),
            BLACK,
        )

        # Side camera housings

        body.box(
            (side * 0.984, 0.782, 0.285),
            (0.095, 0.155, 0.053),
            BLACK,
        )

        body.box(
            (side * 1.025, 0.751, 0.285),
            (0.018, 0.058, 0.033),
            GLASS_LIGHT,
        )

        # Door seams

        for y in (-0.88, 0.90):

            w, belt, roof, rw = profile(y)

            body.box(
                (side * (w - 0.005), y, -0.087),
                (0.017, 0.013, 0.525),
                GOLD_DARK,
            )

        # Flush door handles

        door = door_left if side == -1 else door_right

        door.box(
            (side * 0.980, -0.575, 0.118),
            (0.023, 0.195, 0.028),
            GOLD_DARK,
        )

        # Small front side marker

        body.box(
            (side * 0.961, 1.924, 0.020),
            (0.020, 0.100, 0.030),
            WHITE_LED,
        )


# ============================================================
# INTERIOR
# ============================================================

def build_interior():

    # Interior floor

    body.box(
        (0, -0.035, -0.387),
        (1.615, 2.230, 0.095),
        INTERIOR,
    )

    for side in (-1, 1):

        x = side * 0.395

        # Seat cushion

        body.box(
            (x, -0.160, -0.178),
            (0.540, 0.560, 0.155),
            SEAT,
        )

        # Seat back

        body.box(
            (x, -0.435, 0.089),
            (0.525, 0.140, 0.590),
            SEAT,
        )

        # Headrest

        body.box(
            (x, -0.455, 0.455),
            (0.323, 0.130, 0.205),
            SEAT,
        )

        # Seat base

        body.box(
            (x, -0.160, -0.300),
            (0.465, 0.485, 0.130),
            BLACK,
        )

    # Minimal dashboard

    body.box(
        (0, 0.821, 0.080),
        (1.525, 0.310, 0.215),
        INTERIOR,
    )

    # Central display

    body.box(
        (0, 0.646, 0.156),
        (0.445, 0.038, 0.253),
        BLACK,
    )

    body.box(
        (0, 0.623, 0.156),
        (0.411, 0.012, 0.219),
        SCREEN,
    )

    # Center console

    body.box(
        (0, -0.025, -0.098),
        (0.210, 0.830, 0.245),
        INTERIOR,
    )

    # Rear cargo separator

    body.box(
        (0, -0.998, -0.040),
        (1.585, 0.100, 0.670),
        INTERIOR,
    )


# ============================================================
# WHEEL BUILDER
#
# Native GTA wheel geometry uses a separable wheel component.
# Local X axis is the axle.
# ============================================================

def build_wheel():

    wheel = Mesh("wheel")

    # Normalized wheel geometry.
    # GTA SA may apply vehicle-specific wheel scaling.

    radius = 0.500
    half_width = 0.165

    def point(x, r, angle):
        return (
            x,
            math.cos(angle) * r,
            math.sin(angle) * r,
        )

    def ring(x1, r1, x2, r2, color):

        for i in range(SEGMENTS):

            a = math.tau * i / SEGMENTS
            b = math.tau * (i + 1) / SEGMENTS
            middle = (a + b) / 2

            desired = (
                0,
                math.cos(middle),
                math.sin(middle),
            )

            wheel.quad(
                point(x1, r1, a),
                point(x1, r1, b),
                point(x2, r2, b),
                point(x2, r2, a),
                color,
                desired,
            )

    def disc(x, inner, outer, color, side):

        for i in range(SEGMENTS):

            a = math.tau * i / SEGMENTS
            b = math.tau * (i + 1) / SEGMENTS

            wheel.quad(
                point(x, inner, a),
                point(x, outer, a),
                point(x, outer, b),
                point(x, inner, b),
                color,
                (side, 0, 0),
            )

    # Tire tread

    ring(
        -half_width + 0.025,
        radius,
        half_width - 0.025,
        radius,
        RUBBER,
    )

    for side in (-1, 1):

        x = side * half_width

        # Rounded tire shoulders

        ring(
            side * (half_width - 0.025),
            radius,
            x,
            0.470,
            RUBBER,
        )

        # Tire side wall

        disc(x, 0.365, 0.470, TIRE_SIDE, side)

        # Black rim ring

        disc(
            x + side * 0.004,
            0.340,
            0.370,
            BLACK,
            side,
        )

        # Outer gold rim ring

        disc(
            x + side * 0.009,
            0.310,
            0.343,
            GOLD_LIGHT,
            side,
        )

        # Aerodynamic gold wheel cover

        disc(
            x + side * 0.012,
            0.001,
            0.313,
            GOLD,
            side,
        )

        # Aerodynamic blade detailing

        for i in range(10):

            a = math.tau * i / 10

            xx = x + side * 0.016

            wheel.quad(
                point(xx, 0.129, a),
                point(xx, 0.290, a + 0.095),
                point(xx, 0.290, a + 0.175),
                point(xx, 0.129, a + 0.080),
                GOLD_DARK,
                (side, 0, 0),
            )

        # Center cap

        disc(
            x + side * 0.020,
            0.001,
            0.107,
            GOLD_LIGHT,
            side,
        )

        disc(
            x + side * 0.023,
            0.001,
            0.062,
            GOLD_DARK,
            side,
        )

    return wheel


# ============================================================
# WHEEL ARCH LINERS
# ============================================================

def build_arch_liners():

    for side in (-1, 1):

        for center_y in (WHEEL_FRONT, WHEEL_REAR):

            for i in range(24):

                a = math.pi * i / 24
                b = math.pi * (i + 1) / 24

                y1 = center_y + math.cos(a) * 0.405
                y2 = center_y + math.cos(b) * 0.405

                z1 = WHEEL_Z + math.sin(a) * 0.405
                z2 = WHEEL_Z + math.sin(b) * 0.405

                body.quad(
                    (side * 0.710, y1, z1),
                    (side * 0.930, y1, z1),
                    (side * 0.930, y2, z2),
                    (side * 0.710, y2, z2),
                    BLACK,
                    (0, -math.cos(a), -math.sin(a)),
                )


# ============================================================
# RENDERWARE MATERIAL EXPORTER
# ============================================================

def export_texture_reference():

    data = rw_struct(pack("I", 0x1102))
    data += rw_string("cyberwhite")
    data += rw_string("")
    data += rw_extension()

    return rw_chunk(0x06, data)


def export_material(color):

    led = color in (WHITE_LED, RED_LED)

    ambient = 1.0
    specular = 0.25
    diffuse = 1.0

    if color in (GLASS, GLASS_LIGHT):
        ambient = 0.85
        specular = 0.75

    if color in (GOLD, GOLD_LIGHT, GOLD_DARK):
        specular = 0.65

    if led:
        ambient = 2.0
        diffuse = 0.3

    data = pack("I", 0)
    data += pack("4B", *color)
    data += pack("II", 0, 1)

    data += pack(
        "3f",
        ambient,
        specular,
        diffuse,
    )

    content = rw_struct(data)
    content += export_texture_reference()
    content += rw_extension()

    return rw_chunk(0x07, content)


def export_material_list(mesh):

    count = len(mesh.materials)

    structure = pack("I", count)
    structure += pack("i", -1) * count

    content = rw_struct(structure)

    for material in mesh.materials:
        content += export_material(material)

    return rw_chunk(0x08, content)


# ============================================================
# RENDERWARE BIN MESH PLUGIN
# ============================================================

def export_binmesh(mesh):

    groups = defaultdict(list)

    for a, b, c, material in mesh.faces:
        groups[material].extend((a, b, c))

    total = sum(len(indices) for indices in groups.values())

    data = pack(
        "III",
        0,                 # Triangle list
        len(groups),
        total,
    )

    for material, indices in sorted(groups.items()):

        data += pack("II", len(indices), material)

        data += pack(
            str(len(indices)) + "I",
            *indices,
        )

    return rw_chunk(0x050E, data)


# ============================================================
# RENDERWARE GEOMETRY EXPORTER
# ============================================================

def export_geometry(mesh):

    if len(mesh.vertices) > 65535:
        raise ValueError(
            f"{mesh.name}: too many vertices for RW geometry."
        )

    vertex_count = len(mesh.vertices)
    triangle_count = len(mesh.faces)

    if vertex_count == 0:
        raise ValueError(
            f"{mesh.name}: geometry is empty."
        )

    # Positions, UVs, normals, lighting and material modulation

    flags = (
        0x0002 |
        0x0004 |
        0x0010 |
        0x0020 |
        0x0040 |
        0x00010000
    )

    data = bytearray()

    data += pack(
        "IIII",
        flags,
        triangle_count,
        vertex_count,
        1,
    )

    # Texture coordinates

    for uv in mesh.uvs:
        data += pack("2f", *uv)

    # RenderWare triangle layout: B, A, Material ID, C

    for a, b, c, material in mesh.faces:
        data += pack("4H", b, a, material, c)

    # Morph target bounding sphere

    minimum = tuple(
        min(v[i] for v in mesh.vertices)
        for i in range(3)
    )

    maximum = tuple(
        max(v[i] for v in mesh.vertices)
        for i in range(3)
    )

    center = mul(add(minimum, maximum), 0.5)

    radius = max(
        length(sub(v, center))
        for v in mesh.vertices
    )

    data += pack("4f", *center, radius)
    data += pack("II", 1, 1)

    for vertex in mesh.vertices:
        data += pack("3f", *vertex)

    for normal in mesh.normals:
        data += pack("3f", *normal)

    content = rw_struct(bytes(data))
    content += export_material_list(mesh)
    content += rw_extension(export_binmesh(mesh))

    return rw_chunk(0x0F, content)


# ============================================================
# VEHICLE FRAMES
# ============================================================

class Vehicle:

    def __init__(self):

        self.frames = []
        self.meshes = []
        self.atomics = []

    def frame(self, name, parent=-1, position=(0, 0, 0)):

        index = len(self.frames)

        self.frames.append({
            "name": name,
            "parent": parent,
            "position": position,
        })

        return index

    def geometry(self, mesh, parent, position=(0, 0, 0)):

        frame_id = self.frame(
            mesh.name,
            parent,
            position,
        )

        geometry_id = len(self.meshes)

        self.meshes.append(mesh)
        self.atomics.append((frame_id, geometry_id))

        return frame_id


def build_vehicle():

    vehicle = Vehicle()

    root = vehicle.frame("infernus")
    chassis_dummy = vehicle.frame("chassis_dummy", root)

    vehicle.geometry(body, chassis_dummy)

    # Door pivots

    left_pivot = (-0.935, 0.900, 0.085)
    right_pivot = (0.935, 0.900, 0.085)

    left_dummy = vehicle.frame(
        "door_lf_dummy",
        chassis_dummy,
        left_pivot,
    )

    right_dummy = vehicle.frame(
        "door_rf_dummy",
        chassis_dummy,
        right_pivot,
    )

    door_left.localize(left_pivot)
    door_right.localize(right_pivot)

    vehicle.geometry(door_left, left_dummy)
    vehicle.geometry(door_right, right_dummy)

    # Wheel dummies

    wheel_rf = vehicle.frame(
        "wheel_rf_dummy",
        chassis_dummy,
        (WHEEL_X, WHEEL_FRONT, WHEEL_Z),
    )

    vehicle.frame(
        "wheel_lf_dummy",
        chassis_dummy,
        (-WHEEL_X, WHEEL_FRONT, WHEEL_Z),
    )

    vehicle.frame(
        "wheel_rb_dummy",
        chassis_dummy,
        (WHEEL_X, WHEEL_REAR, WHEEL_Z),
    )

    vehicle.frame(
        "wheel_lb_dummy",
        chassis_dummy,
        (-WHEEL_X, WHEEL_REAR, WHEEL_Z),
    )

    # GTA's vehicle component system normally duplicates
    # the wheel template onto the remaining wheel dummies.

    wheel = build_wheel()

    vehicle.geometry(wheel, wheel_rf)

    # Vehicle helper frames

    helpers = [
        ("ped_frontseat", (0.395, -0.125, -0.110)),
        ("headlights", (0.610, 2.305, 0.020)),
        ("taillights", (0.615, -2.315, 0.100)),
        ("engine", (0.000, 1.350, -0.180)),
        ("petrolcap", (-0.945, -1.410, 0.175)),
        ("exhaust", (0.000, -2.000, -0.550)),
    ]

    for name, position in helpers:

        vehicle.frame(
            name,
            chassis_dummy,
            position,
        )

    return vehicle


# ============================================================
# RENDERWARE FRAME LIST
# ============================================================

def export_frames(vehicle):

    identity = (
        1.0, 0.0, 0.0,
        0.0, 1.0, 0.0,
        0.0, 0.0, 1.0,
    )

    data = pack("I", len(vehicle.frames))

    for frame in vehicle.frames:

        data += pack("9f", *identity)
        data += pack("3f", *frame["position"])
        data += pack("iI", frame["parent"], 0)

    content = rw_struct(data)

    for frame in vehicle.frames:

        name = frame["name"].encode("ascii")

        frame_name_plugin = rw_chunk(
            0x0253F2FE,
            name,
        )

        content += rw_extension(frame_name_plugin)

    return rw_chunk(0x0E, content)


# ============================================================
# COLLISION MODEL
#
# GTA San Andreas COL2 format
# ============================================================

def build_collision():

    minimum = (-1.05, -2.36, -0.68)
    maximum = (1.05, 2.36, 0.95)

    center = (0.0, 0.0, 0.075)
    radius = 2.80

    spheres = [
        ((-0.530, 1.650, -0.180), 0.385),
        (( 0.530, 1.650, -0.180), 0.385),

        ((-0.555, 0.790, -0.100), 0.410),
        (( 0.555, 0.790, -0.100), 0.410),

        ((-0.555, -0.100, -0.075), 0.410),
        (( 0.555, -0.100, -0.075), 0.410),

        ((-0.555, -0.940, -0.100), 0.410),
        (( 0.555, -0.940, -0.100), 0.410),

        ((-0.530, -1.735, -0.140), 0.400),
        (( 0.530, -1.735, -0.140), 0.400),

        ((0.000, 1.930, -0.160), 0.355),
        ((0.000, -1.945, -0.120), 0.350),

        ((-0.335, -0.140, 0.365), 0.430),
        (( 0.335, -0.140, 0.365), 0.430),
    ]

    boxes = [
        (
            (-0.905, -2.120, -0.445),
            (0.905, 2.120, 0.155),
        ),
        (
            (-0.715, -1.085, 0.100),
            (0.715, 0.785, 0.700),
        ),
    ]

    collision_vertices = []
    collision_faces = []

    sections = [
        (-2.24, 0.795, 0.150),
        (-1.58, 0.935, 0.475),
        (-0.85, 0.925, 0.740),
        (-0.10, 0.910, 0.865),
        ( 0.65, 0.920, 0.725),
        ( 1.45, 0.935, 0.330),
        ( 2.24, 0.795, 0.045),
    ]

    # Simplified collision hull

    for y, width, height in sections:

        collision_vertices.extend([
            (-width, y, -0.445),
            ( width, y, -0.445),
            ( width, y,  0.075),
            ( width * 0.825, y, height),
            (-width * 0.825, y, height),
            (-width, y, 0.075),
        ])

    def collision_triangle(a, b, c, desired):

        va = collision_vertices[a]
        vb = collision_vertices[b]
        vc = collision_vertices[c]

        normal = cross(sub(vb, va), sub(vc, va))

        if length(normal) < 0.000001:
            return

        if dot(normal, desired) < 0:
            b, c = c, b

        collision_faces.append((a, b, c))

    def collision_quad(a, b, c, d, desired):

        collision_triangle(a, b, c, desired)
        collision_triangle(a, c, d, desired)

    directions = [
        (0, 0, -1),
        (1, 0, 0),
        (1, 0, 1),
        (0, 0, 1),
        (-1, 0, 1),
        (-1, 0, 0),
    ]

    for i in range(len(sections) - 1):

        current = i * 6
        following = (i + 1) * 6

        for j in range(6):

            next_j = (j + 1) % 6

            collision_quad(
                current + j,
                current + next_j,
                following + next_j,
                following + j,
                directions[j],
            )

    # Front and rear collision caps

    for index, direction in (
        (0, -1),
        ((len(sections) - 1) * 6, 1),
    ):

        for j in range(1, 5):

            collision_triangle(
                index,
                index + j,
                index + j + 1,
                (0, direction, 0),
            )

    # Collision surface properties

    surface = 0
    flags = 0
    brightness = 0
    light = 0

    sphere_data = bytearray()

    for position, sphere_radius in spheres:

        sphere_data += pack(
            "4f4B",
            *position,
            sphere_radius,
            surface,
            flags,
            brightness,
            light,
        )

    box_data = bytearray()

    for box_min, box_max in boxes:

        box_data += pack(
            "6f4B",
            *box_min,
            *box_max,
            surface,
            flags,
            brightness,
            light,
        )

    # COL2 stores compressed vertex coordinates.
    # One world unit equals 128 integer units.

    vertex_data = bytearray()

    for vertex in collision_vertices:

        compressed = tuple(
            int(round(value * 128.0))
            for value in vertex
        )

        vertex_data += pack("3h", *compressed)

    while len(vertex_data) % 4:
        vertex_data += b"\0"

    face_data = bytearray()

    for a, b, c in collision_faces:

        face_data += pack(
            "3H2B",
            a,
            b,
            c,
            surface,
            light,
        )

    # COL2 offsets are relative to byte 4
    # of the complete collision file.

    header_size = 108

    sphere_offset = header_size - 4

    box_offset = (
        sphere_offset +
        len(sphere_data)
    )

    vertex_offset = (
        box_offset +
        len(box_data)
    )

    face_offset = (
        vertex_offset +
        len(vertex_data)
    )

    payload = bytearray()

    # Model name and ID

    payload += fixed_string(VEHICLE, 22)
    payload += pack("H", 411)

    # Bounding box and bounding sphere

    payload += pack("3f", *minimum)
    payload += pack("3f", *maximum)
    payload += pack("3f", *center)
    payload += pack("f", radius)

    # Collision element counts

    payload += pack(
        "3H2B",
        len(spheres),
        len(boxes),
        len(collision_faces),
        0,
        0,
    )

    # Collision flags: collision data present

    payload += pack("I", 0x02)

    # Data offsets

    payload += pack(
        "6I",
        sphere_offset,
        box_offset,
        0,
        vertex_offset,
        face_offset,
        0,
    )

    if len(payload) + 8 != header_size:
        raise ValueError("Invalid COL2 header size.")

    payload += sphere_data
    payload += box_data
    payload += vertex_data
    payload += face_data

    return (
        b"COL2" +
        pack("I", len(payload)) +
        bytes(payload)
    )


# ============================================================
# RENDERWARE ATOMIC EXPORTER
# ============================================================

def export_atomic(frame_id, geometry_id):

    structure = pack(
        "4I",
        frame_id,
        geometry_id,
        0x05,
        0,
    )

    content = rw_struct(structure)
    content += rw_extension()

    return rw_chunk(0x14, content)


# ============================================================
# RENDERWARE GEOMETRY LIST
# ============================================================

def export_geometry_list(vehicle):

    content = rw_struct(
        pack("I", len(vehicle.meshes))
    )

    for mesh in vehicle.meshes:

        content += export_geometry(mesh)

    return rw_chunk(0x1A, content)


# ============================================================
# COMPLETE DFF EXPORTER
# ============================================================

def export_dff(vehicle, collision):

    # RenderWare Clump structure
    # Atomic count, lights count, cameras count

    clump = rw_struct(
        pack(
            "III",
            len(vehicle.atomics),
            0,
            0,
        )
    )

    clump += export_frames(vehicle)

    clump += export_geometry_list(vehicle)

    for frame_id, geometry_id in vehicle.atomics:

        clump += export_atomic(
            frame_id,
            geometry_id,
        )

    # Rockstar embedded collision model plugin

    collision_plugin = rw_chunk(
        0x0253F2FA,
        collision,
    )

    clump += rw_extension(collision_plugin)

    return rw_chunk(0x10, clump)


# ============================================================
# PROCEDURAL TEXTURE GENERATOR
# Direct3D 9 / GTA San Andreas Classic PC
# ============================================================

def solid_texture(width, height, color):

    r, g, b, a = color

    # Direct3D A8R8G8B8 is stored in BGRA byte order.

    pixel = pack("4B", b, g, r, a)

    return pixel * (width * height)


def export_native_texture(
    name,
    width,
    height,
    pixels,
):

    if len(pixels) != width * height * 4:

        raise ValueError(
            f"{name}: invalid texture pixel count."
        )

    data = bytearray()

    # RenderWare platform ID: Direct3D 9

    data += pack("I", 9)

    # Linear texture filtering
    # Wrap addressing for U and V

    data += pack("I", 0x1102)

    # Texture name and alpha mask name

    data += fixed_string(name, 32)
    data += fixed_string("", 32)

    # Raster format: 32-bit RGBA8888

    data += pack("I", 0x0500)

    # D3DFMT_A8R8G8B8

    data += pack("I", 21)

    # Dimensions

    data += pack(
        "HH",
        width,
        height,
    )

    # Depth, mipmap count, raster type, flags

    data += pack(
        "4B",
        32,
        1,
        4,
        0,
    )

    # Base mipmap

    data += pack("I", len(pixels))
    data += pixels

    content = rw_struct(bytes(data))
    content += rw_extension()

    return rw_chunk(0x15, content)


# ============================================================
# COMPLETE TXD EXPORTER
# ============================================================

def export_txd():

    # White texture allows RenderWare material colors
    # to determine the final appearance of every component.

    width = 64
    height = 64

    pixels = solid_texture(
        width,
        height,
        (255, 255, 255, 255),
    )

    textures = [
        export_native_texture(
            "cyberwhite",
            width,
            height,
            pixels,
        ),
    ]

    # Texture dictionary structure
    # Texture count and D3D9 device ID

    content = rw_struct(
        pack(
            "HH",
            len(textures),
            2,
        )
    )

    for texture in textures:

        content += texture

    content += rw_extension()

    return rw_chunk(0x16, content)


# ============================================================
# MODEL VALIDATION
# ============================================================

def validate_mesh(mesh):

    if not mesh.vertices:

        raise ValueError(
            f"{mesh.name}: missing vertices."
        )

    if not mesh.faces:

        raise ValueError(
            f"{mesh.name}: missing triangles."
        )

    if len(mesh.vertices) != len(mesh.normals):

        raise ValueError(
            f"{mesh.name}: normal count mismatch."
        )

    if len(mesh.vertices) != len(mesh.uvs):

        raise ValueError(
            f"{mesh.name}: UV count mismatch."
        )

    if len(mesh.vertices) > 65535:

        raise ValueError(
            f"{mesh.name}: vertex limit exceeded."
        )

    for vertex in mesh.vertices:

        if not all(math.isfinite(v) for v in vertex):

            raise ValueError(
                f"{mesh.name}: invalid vertex."
            )

    for normal in mesh.normals:

        if abs(length(normal) - 1.0) > 0.001:

            raise ValueError(
                f"{mesh.name}: invalid normal."
            )

    for a, b, c, material in mesh.faces:

        if min(a, b, c) < 0:

            raise ValueError(
                f"{mesh.name}: negative vertex index."
            )

        if max(a, b, c) >= len(mesh.vertices):

            raise ValueError(
                f"{mesh.name}: invalid vertex index."
            )

        if not 0 <= material < len(mesh.materials):

            raise ValueError(
                f"{mesh.name}: invalid material index."
            )


def validate_vehicle(vehicle):

    required_frames = {
        "chassis_dummy",
        "chassis",
        "wheel_rf_dummy",
        "wheel_lf_dummy",
        "wheel_rb_dummy",
        "wheel_lb_dummy",
        "door_lf_dummy",
        "door_rf_dummy",
        "door_lf_ok",
        "door_rf_ok",
        "wheel",
        "ped_frontseat",
    }

    existing_frames = {
        frame["name"]
        for frame in vehicle.frames
    }

    missing = required_frames - existing_frames

    if missing:

        raise ValueError(
            "Missing vehicle frames: " +
            ", ".join(sorted(missing))
        )

    for index, frame in enumerate(vehicle.frames):

        parent = frame["parent"]

        if parent < -1 or parent >= index:

            raise ValueError(
                f"Invalid parent for {frame['name']}."
            )

    for mesh in vehicle.meshes:

        validate_mesh(mesh)

    for frame_id, geometry_id in vehicle.atomics:

        if not 0 <= frame_id < len(vehicle.frames):

            raise ValueError("Invalid atomic frame.")

        if not 0 <= geometry_id < len(vehicle.meshes):

            raise ValueError("Invalid atomic geometry.")


def validate_rw_file(data, expected_id):

    if len(data) < 12:

        raise ValueError("RenderWare file too small.")

    chunk_id, size, version = struct.unpack_from(
        "<III",
        data,
        0,
    )

    if chunk_id != expected_id:

        raise ValueError(
            f"Unexpected RW chunk: {chunk_id:#x}"
        )

    if size != len(data) - 12:

        raise ValueError(
            "RenderWare chunk length mismatch."
        )

    if version != RW_VERSION:

        raise ValueError(
            "Unexpected RenderWare version."
        )


def validate_collision(data):

    if data[:4] != b"COL2":

        raise ValueError("Missing COL2 signature.")

    size = struct.unpack_from("<I", data, 4)[0]

    if size != len(data) - 8:

        raise ValueError("Invalid collision file size.")

    offsets = struct.unpack_from("<6I", data, 84)

    for offset in offsets:

        if offset and not 108 <= offset + 4 < len(data):

            raise ValueError(
                "Collision offset outside file."
            )


# ============================================================
# OPTIONAL OBJ PREVIEW EXPORT
#
# Can be opened using Blender, MeshLab or other OBJ viewers.
# Does not require Blender to generate.
# ============================================================

def export_preview(vehicle, directory):

    obj_path = directory / "Cybercab_Preview.obj"
    mtl_path = directory / "Cybercab_Preview.mtl"

    lines = [
        "# Procedural Cybercab preview",
        "mtllib Cybercab_Preview.mtl",
    ]

    materials = {}

    vertex_offset = 1

    def world_position(frame_id):

        position = (0.0, 0.0, 0.0)

        while frame_id >= 0:

            frame = vehicle.frames[frame_id]

            position = add(
                position,
                frame["position"],
            )

            frame_id = frame["parent"]

        return position

    def append_mesh(mesh, origin, name, scale=1.0):

        nonlocal vertex_offset

        lines.append(f"o {name}")

        for vertex in mesh.vertices:

            x, y, z = add(
                mul(vertex, scale),
                origin,
            )

            # Convert Z-up coordinates to Y-up.

            lines.append(
                f"v {x:.6f} {z:.6f} {-y:.6f}"
            )

        for normal in mesh.normals:

            x, y, z = normal

            lines.append(
                f"vn {x:.6f} {z:.6f} {-y:.6f}"
            )

        current_material = None

        for a, b, c, material_id in mesh.faces:

            color = mesh.materials[material_id]

            if color not in materials:

                materials[color] = (
                    f"material_{len(materials):03d}"
                )

            material_name = materials[color]

            if material_name != current_material:

                lines.append(
                    f"usemtl {material_name}"
                )

                current_material = material_name

            a += vertex_offset
            b += vertex_offset
            c += vertex_offset

            lines.append(
                f"f {a}//{a} {b}//{b} {c}//{c}"
            )

        vertex_offset += len(mesh.vertices)

    wheel_mesh = None

    for frame_id, geometry_id in vehicle.atomics:

        mesh = vehicle.meshes[geometry_id]

        if mesh.name == "wheel":

            wheel_mesh = mesh
            continue

        append_mesh(
            mesh,
            world_position(frame_id),
            mesh.name,
        )

    # Preview all four wheels instead of the single
    # GTA wheel template.

    if wheel_mesh is not None:

        for side in (-1, 1):

            for y in (WHEEL_FRONT, WHEEL_REAR):

                name = (
                    "wheel_" +
                    ("l" if side == -1 else "r") +
                    ("f" if y > 0 else "b")
                )

                append_mesh(
                    wheel_mesh,
                    (side * WHEEL_X, y, WHEEL_Z),
                    name,
                    WHEEL_RADIUS / 0.5,
                )

    obj_path.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
    )

    mtl_lines = []

    for color, name in materials.items():

        r, g, b, a = [
            channel / 255.0
            for channel in color
        ]

        mtl_lines.extend([
            f"newmtl {name}",
            f"Ka {r:.5f} {g:.5f} {b:.5f}",
            f"Kd {r:.5f} {g:.5f} {b:.5f}",
            "Ks 0.35 0.35 0.35",
            "Ns 72.0",
            f"d {a:.5f}",
            "illum 2",
        ])

        if color in (WHITE_LED, RED_LED):

            mtl_lines.append(
                f"Ke {r:.5f} {g:.5f} {b:.5f}"
            )

        mtl_lines.append("")

    mtl_path.write_text(
        "\n".join(mtl_lines),
        encoding="utf-8",
    )


# ============================================================
# INSTALLATION README
# ============================================================

def create_readme():

    text = """
============================================================
TESLA CYBERCAB - GTA SAN ANDREAS CLASSIC PC
Procedural vehicle replacement
============================================================

Replacement vehicle: Infernus
Vehicle ID: 411

FILES
------------------------------------------------------------

infernus.dff
    Vehicle geometry, component hierarchy and collision.

infernus.txd
    Direct3D 9 texture dictionary.

INSTALLATION
------------------------------------------------------------

1. Install GTA San Andreas Classic PC Mod Loader.

2. Copy the entire "Tesla Cybercab" folder into:

   GTA San Andreas/modloader/

3. The resulting paths should be:

   modloader/Tesla Cybercab/infernus.dff
   modloader/Tesla Cybercab/infernus.txd

4. Disable other mods replacing the Infernus.

5. Start GTA San Andreas.

6. Find an Infernus or spawn vehicle ID 411 using
   your preferred vehicle spawning tool.

UNINSTALLATION
------------------------------------------------------------

Remove the Tesla Cybercab folder from modloader.

No original game archives need to be modified.

COMPATIBILITY
------------------------------------------------------------

Designed for GTA San Andreas Classic PC.

Not designed for Definitive Edition, GTA V,
Android or console versions.

NOTES
------------------------------------------------------------

This is an experimental procedural approximation.

The model uses fixed champagne-gold materials,
dark opaque glass and decorative LED-colored materials.

The original Infernus handling, wheel scaling,
vehicle sounds and gameplay properties remain unchanged.

Custom butterfly-door animations, autonomous driving,
functional LED illumination and electric vehicle sounds
are not included.

The RenderWare exporter and vehicle hierarchy require
in-game compatibility testing.

If the game crashes or the vehicle does not render,
remove the mod folder and inspect the generated model
with a compatible RenderWare editing tool.

Keep a backup of your game installation.
============================================================
"""

    (OUTPUT / "README.txt").write_text(
        text.strip() + "\n",
        encoding="utf-8",
    )


# ============================================================
# BUILD STATISTICS
# ============================================================

def create_build_report(
    vehicle,
    dff,
    txd,
    collision,
):

    total_vertices = sum(
        len(mesh.vertices)
        for mesh in vehicle.meshes
    )

    total_faces = sum(
        len(mesh.faces)
        for mesh in vehicle.meshes
    )

    report = [
        "CYBERCAB BUILD REPORT",
        "=" * 50,
        "",
        f"Vehicle: {VEHICLE}",
        "Vehicle ID: 411",
        f"RenderWare version: {RW_VERSION:#010x}",
        "",
        f"Frames: {len(vehicle.frames)}",
        f"Geometries: {len(vehicle.meshes)}",
        f"Atomics: {len(vehicle.atomics)}",
        f"Vertices: {total_vertices}",
        f"Triangles: {total_faces}",
        "",
        f"DFF size: {len(dff):,} bytes",
        f"TXD size: {len(txd):,} bytes",
        f"COL2 size: {len(collision):,} bytes",
        "",
        "GEOMETRY DETAILS",
        "-" * 50,
    ]

    for mesh in vehicle.meshes:

        report.extend([
            "",
            f"Name: {mesh.name}",
            f"Vertices: {len(mesh.vertices)}",
            f"Triangles: {len(mesh.faces)}",
            f"Materials: {len(mesh.materials)}",
        ])

    report.extend([
        "",
        "FRAME HIERARCHY",
        "-" * 50,
    ])

    for index, frame in enumerate(vehicle.frames):

        report.append(
            f"{index:02d} | "
            f"{frame['name']:<22} | "
            f"Parent: {frame['parent']:3d}"
        )

    report.extend([
        "",
        "Internal structural checks: PASSED",
        "GTA SA runtime compatibility: UNVERIFIED",
    ])

    (OUTPUT / "BUILD_REPORT.txt").write_text(
        "\n".join(report) + "\n",
        encoding="utf-8",
    )

    return total_vertices, total_faces


# ============================================================
# ZIP PACKAGE
# ============================================================

def package_mod():

    zip_path = OUTPUT / "Tesla_Cybercab_GTASA.zip"

    with zipfile.ZipFile(
        zip_path,
        "w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
    ) as archive:

        for extension in ("dff", "txd"):

            filename = f"{VEHICLE}.{extension}"

            source = MOD_FOLDER / filename

            archive.write(
                source,
                f"Tesla Cybercab/{filename}",
            )

        archive.write(
            OUTPUT / "README.txt",
            "README.txt",
        )

        archive.write(
            OUTPUT / "BUILD_REPORT.txt",
            "BUILD_REPORT.txt",
        )

    # Verify ZIP integrity

    with zipfile.ZipFile(zip_path, "r") as archive:

        damaged = archive.testzip()

        if damaged is not None:

            raise RuntimeError(
                f"ZIP verification failed: {damaged}"
            )

    return zip_path


# ============================================================
# MAIN BUILD PIPELINE
# ============================================================

def main():

    print()
    print("=" * 60)
    print(" TESLA CYBERCAB - GTA SAN ANDREAS GENERATOR")
    print(" Infernus replacement | Vehicle ID 411")
    print("=" * 60)
    print()

    OUTPUT.mkdir(
        parents=True,
        exist_ok=True,
    )

    MOD_FOLDER.mkdir(
        parents=True,
        exist_ok=True,
    )

    preview_folder = OUTPUT / "3D_Preview"

    preview_folder.mkdir(
        parents=True,
        exist_ok=True,
    )

    print("[01/13] Generating aerodynamic body...")

    build_body()

    print("[02/13] Adding exterior details and LED bars...")

    build_exterior()

    print("[03/13] Building two-seat interior...")

    build_interior()

    print("[04/13] Building wheel arch liners...")

    build_arch_liners()

    print("[05/13] Creating wheels and component hierarchy...")

    vehicle = build_vehicle()

    print("[06/13] Validating vehicle geometry...")

    validate_vehicle(vehicle)

    print("[07/13] Generating COL2 collision model...")

    collision = build_collision()

    validate_collision(collision)

    print("[08/13] Exporting RenderWare DFF...")

    dff = export_dff(
        vehicle,
        collision,
    )

    validate_rw_file(dff, 0x10)

    dff_path = MOD_FOLDER / f"{VEHICLE}.dff"

    dff_path.write_bytes(dff)

    print("[09/13] Exporting Direct3D 9 TXD...")

    txd = export_txd()

    validate_rw_file(txd, 0x16)

    txd_path = MOD_FOLDER / f"{VEHICLE}.txd"

    txd_path.write_bytes(txd)

    print("[10/13] Exporting optional OBJ preview...")

    export_preview(
        vehicle,
        preview_folder,
    )

    print("[11/13] Writing installation instructions...")

    create_readme()

    print("[12/13] Creating build report...")

    total_vertices, total_faces = create_build_report(
        vehicle,
        dff,
        txd,
        collision,
    )

    print("[13/13] Compressing Mod Loader package...")

    zip_path = package_mod()

    print()
    print("=" * 60)
    print(" BUILD COMPLETE")
    print("=" * 60)
    print()

    print(f"Vertices:      {total_vertices:,}")
    print(f"Triangles:     {total_faces:,}")
    print(f"Frames:        {len(vehicle.frames)}")
    print(f"Geometries:    {len(vehicle.meshes)}")
    print()

    print(f"DFF:           {len(dff) / 1024:.2f} KB")
    print(f"TXD:           {len(txd) / 1024:.2f} KB")
    print(f"Collision:     {len(collision) / 1024:.2f} KB")
    print(f"ZIP:           {zip_path.stat().st_size / 1024:.2f} KB")

    print()
    print("MOD FOLDER:")
    print(MOD_FOLDER)

    print()
    print("INSTALLABLE ZIP:")
    print(zip_path)

    print()
    print("3D PREVIEW:")
    print(preview_folder / "Cybercab_Preview.obj")

    print()
    print("INSTALLATION:")
    print("Copy the Tesla Cybercab folder into:")
    print("GTA San Andreas/modloader/")

    print()
    print("Internal structural checks passed.")
    print("In-game compatibility remains unverified.")
    print("=" * 60)
    print()


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":

    try:

        main()

    except Exception as error:

        print()
        print("=" * 60)
        print(" BUILD FAILED")
        print("=" * 60)
        print()
        print(f"Error: {error}")
        print()

        raise