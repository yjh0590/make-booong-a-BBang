# 게임 그림을 Blender(Cycles)로 렌더한다.
# 실행: blender -b -P tools/render.py -- [그룹 ...]   (food, people, scene; 생략하면 전부)
import bpy, bmesh, math, os, random, sys
import numpy as np
from mathutils import Vector, noise as mnoise

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets')
os.makedirs(OUT, exist_ok=True)

# ---------------------------------------------------------------- 공통
def reset(w, h, samples=48, transparent=True):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    for kind in ('OPTIX', 'CUDA'):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            for d in prefs.devices:
                d.use = d.type == kind
            s.cycles.device = 'GPU'
            break
        except TypeError:
            pass
    s.cycles.samples = samples
    s.cycles.use_denoising = True
    s.render.resolution_x, s.render.resolution_y = w, h
    s.render.film_transparent = transparent
    s.view_settings.view_transform = 'Standard'
    s.render.image_settings.file_format = 'WEBP'
    s.render.image_settings.color_mode = 'RGBA' if transparent else 'RGB'
    s.render.image_settings.quality = 86
    world = bpy.data.worlds.new('w')
    s.world = world
    world.use_nodes = True
    return s

def ambient(color, strength):
    bg = bpy.context.scene.world.node_tree.nodes['Background']
    bg.inputs[0].default_value = (*color, 1)
    bg.inputs[1].default_value = strength

def render(name):
    bpy.context.scene.render.filepath = os.path.join(OUT, name + '.webp')
    bpy.ops.render.render(write_still=True)

def link(obj):
    bpy.context.scene.collection.objects.link(obj)
    return obj

def lin(c):
    return tuple(((v / 255) / 12.92 if v / 255 <= 0.04045 else (((v / 255) + 0.055) / 1.055) ** 2.4) for v in c)

def mat(name, color=(128, 128, 128), rough=0.6, metal=0.0, emit=None, emit_strength=0.0, bump=0.0, bump_scale=60, vcol=False, alpha=1.0, coat=0.0, sss=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*lin(color), 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    b.inputs['Alpha'].default_value = alpha
    b.inputs['Coat Weight'].default_value = coat
    if sss:
        b.inputs['Subsurface Weight'].default_value = sss
        b.inputs['Subsurface Scale'].default_value = 0.05
    if emit:
        b.inputs['Emission Color'].default_value = (*lin(emit), 1)
        b.inputs['Emission Strength'].default_value = emit_strength
    if vcol:
        a = nt.nodes.new('ShaderNodeAttribute')
        a.attribute_name = 'col'
        nt.links.new(a.outputs['Color'], b.inputs['Base Color'])
    if bump:
        tc = nt.nodes.new('ShaderNodeTexCoord')
        n = nt.nodes.new('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value = bump_scale
        n.inputs['Detail'].default_value = 4
        bp = nt.nodes.new('ShaderNodeBump')
        bp.inputs['Strength'].default_value = bump
        bp.inputs['Distance'].default_value = 0.04
        nt.links.new(tc.outputs['Object'], n.inputs['Vector'])
        nt.links.new(n.outputs['Fac'], bp.inputs['Height'])
        nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])
    return m

def sun(rot, energy, color=(1, 1, 1), angle=15):
    l = bpy.data.lights.new('sun', 'SUN')
    l.energy, l.color, l.angle = energy, color, math.radians(angle)
    o = link(bpy.data.objects.new('sun', l))
    o.rotation_euler = [math.radians(v) for v in rot]
    return o

def point(loc, energy, color=(1, 1, 1), radius=0.2):
    l = bpy.data.lights.new('p', 'POINT')
    l.energy, l.color, l.shadow_soft_size = energy, color, radius
    o = link(bpy.data.objects.new('p', l))
    o.location = loc
    return o

def camera(loc, target, lens=50, ortho=None, dof=None, fstop=2.0):
    cam = bpy.data.cameras.new('c')
    o = link(bpy.data.objects.new('c', cam))
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    if ortho:
        cam.type, cam.ortho_scale = 'ORTHO', ortho
    else:
        cam.lens = lens
    if dof:
        cam.dof.use_dof, cam.dof.focus_distance, cam.dof.aperture_fstop = True, dof, fstop
    bpy.context.scene.camera = o
    return o

# ---------------------------------------------------------------- 붕어 높이맵 (360x250 설계 좌표)
W, H, S = 360, 250, 1.6
GW, GH = int(W * S), int(H * S)
XS, YS = np.meshgrid(np.arange(GW) / S, np.arange(GH) / S)

def bez(p0, p1, p2, p3, n=40):
    t = np.linspace(0, 1, n)[:, None]
    return (1-t)**3*np.array(p0) + 3*(1-t)**2*t*np.array(p1) + 3*(1-t)*t**2*np.array(p2) + t**3*np.array(p3)

def path(start, segs):
    pts, cur = [], start
    for c1, c2, end in segs:
        pts.append(bez(cur, c1, c2, end))
        cur = end
    return np.vstack(pts)

def quad(p0, c, p1):
    p0, c, p1 = map(np.array, (p0, c, p1))
    return bez(p0, p0 + 2/3*(c-p0), p1 + 2/3*(c-p1), p1)

OUTLINE = path((30, 132), [((38, 92), (78, 62), (128, 56)), ((140, 34), (190, 28), (214, 48)), ((218, 56), (216, 60), (214, 66)),
    ((240, 76), (258, 92), (272, 104)), ((290, 84), (312, 56), (338, 52)), ((336, 82), (322, 104), (314, 124)),
    ((324, 146), (338, 170), (336, 200)), ((310, 196), (290, 170), (272, 150)), ((252, 172), (224, 186), (200, 190)),
    ((198, 212), (164, 222), (144, 196)), ((92, 194), (46, 174), (30, 132))])

def inside(poly):
    res = np.zeros(XS.shape, bool)
    for (x1, y1), (x2, y2) in zip(poly, np.roll(poly, -1, axis=0)):
        if y1 == y2:
            continue
        cross = ((y1 > YS) != (y2 > YS)) & (XS < (x2 - x1) * (YS - y1) / (y2 - y1) + x1)
        res ^= cross
    return res

def stroke_dist(lines):
    d = np.full(XS.shape, 1e9)
    for line in lines:
        for (x1, y1), (x2, y2) in zip(line[:-1], line[1:]):
            x0, x3 = max(0, int((min(x1, x2)-14)*S)), min(GW, int((max(x1, x2)+14)*S)+1)
            y0, y3 = max(0, int((min(y1, y2)-14)*S)), min(GH, int((max(y1, y2)+14)*S)+1)
            px, py = XS[y0:y3, x0:x3], YS[y0:y3, x0:x3]
            dx, dy = x2-x1, y2-y1
            t = np.clip(((px-x1)*dx + (py-y1)*dy) / (dx*dx+dy*dy+1e-9), 0, 1)
            d[y0:y3, x0:x3] = np.minimum(d[y0:y3, x0:x3], np.hypot(px-x1-t*dx, py-y1-t*dy))
    return d

def detail_lines():
    lines = [bez((118, 68), (146, 100), (146, 152), (112, 188)), quad((32, 134), (52, 138), (62, 148))]
    a = np.linspace(0, 2*math.pi, 48)
    lines.append(np.c_[78 + 17*np.cos(a), 108 + 17*np.sin(a)])
    b = np.linspace(-1.25, 1.25, 16)
    for col in range(6):
        for row in range(-4, 5):
            cx, cy = 146 + col*23, 122 + row*25 + (col % 2)*12
            if ((cx-190)/80)**2 + ((cy-122)/56)**2 > 1.1:
                continue
            lines.append(np.c_[cx + 15*np.cos(b), cy + 15*np.sin(b)])
    for i in range(5):
        lines.append(quad((282, 116+i*6), (300, 96+i*16), (328, 64+i*32)))
        lines.append(quad((150+i*13, 62-i), (160+i*13, 48), (166+i*13, 40+i*2)))
    for i in range(3):
        lines.append(quad((160+i*13, 190), (162+i*13, 200), (166+i*12, 208-i*4)))
    lines.append(quad((96, 60), (170, 64), (262, 100)))
    return lines

def blur(a, r):
    for axis in (0, 1, 0, 1):
        pad = [(r+1, r) if i == axis else (0, 0) for i in range(2)]
        c = np.cumsum(np.pad(a, pad, mode='edge'), axis=axis)
        n = a.shape[axis]
        a = (np.take(c, range(2*r+1, 2*r+1+n), axis) - np.take(c, range(n), axis)) / (2*r+1)
    return a

def noisemap(scale, seed=0.0):
    nw, nh = int(W/scale)+3, int(H/scale)+3
    rng = np.random.default_rng(int(scale*97 + seed*13) + 5)
    g = rng.random((nh, nw))
    x, y = XS/scale, YS/scale
    xi, yi = x.astype(int), y.astype(int)
    u, v = x-xi, y-yi
    u, v = u*u*(3-2*u), v*v*(3-2*v)
    return (g[yi, xi]*(1-u)*(1-v) + g[yi, xi+1]*u*(1-v) + g[yi+1, xi]*(1-u)*v + g[yi+1, xi+1]*u*v)

def smooth(a, b, v):
    t = np.clip((v-a)/(b-a), 0, 1)
    return t*t*(3-2*t)

class Fish:
    def __init__(self):
        self.m = inside(OUTLINE).astype(float)
        edge_d = stroke_dist([np.vstack([OUTLINE, OUTLINE[:1]])])
        d = np.where(self.m > 0, np.minimum(edge_d, 1e3), 0)
        dist = np.where(d > 100, np.nan, d)
        deep = blur(self.m, int(17*S))
        d = np.where(np.isnan(dist), 14.0, dist)
        self.groove = np.exp(-(stroke_dist(detail_lines())/2.6)**2) * self.m
        dome = np.clip((deep-0.45)/0.55, 0, 1)**0.6
        rim = np.sqrt(np.clip(np.minimum(d, 9)/9, 0, 1))
        eye = np.hypot(XS-78, YS-108)
        self.pupil = smooth(9.5, 6.5, eye)
        h = rim*9 + dome*30 - self.groove*4.5 + np.sqrt(np.clip(1-(eye/10)**2, 0, 1))*6
        self.h = blur(h, 1) * self.m + (noisemap(3.0)-0.5)*0.8*self.m
        self.edge = 1 - np.clip((deep-0.5)*2.2, 0, 1)
        spread = blur(self.m, int(9*S))
        n = noisemap(17)*0.7 + noisemap(5)*0.3
        self.flash = np.clip(smooth(0, 0.06, spread - (0.36 - n*0.34)), 0, 1)

U = 1/100  # 설계 1px = 0.01m

def grid_mesh(name, h, keep, colors, material):
    """높이맵 → 메시. keep 안쪽 격자만 만든다. colors: (GH,GW,3) sRGB"""
    idx = -np.ones(keep.shape, int)
    ys, xs = np.nonzero(keep)
    idx[ys, xs] = np.arange(len(ys))
    verts = np.c_[(xs/S - W/2)*U, (H/2 - ys/S)*U, h[ys, xs]*U]
    a, b, c, d = idx[:-1, :-1], idx[1:, :-1], idx[1:, 1:], idx[:-1, 1:]
    ok = (a >= 0) & (b >= 0) & (c >= 0) & (d >= 0)
    faces = np.c_[a[ok], b[ok], c[ok], d[ok]]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts.tolist(), [], faces.tolist())
    for p in me.polygons:
        p.use_smooth = True
    if colors is not None:
        col = me.color_attributes.new('col', 'FLOAT_COLOR', 'POINT')
        srgb = colors[ys, xs]/255
        linear = np.where(srgb <= 0.04045, srgb/12.92, ((srgb+0.055)/1.055)**2.4)
        col.data.foreach_set('color', np.c_[linear, np.ones(len(ys))].astype(np.float32).ravel())
    me.materials.append(material)
    return link(bpy.data.objects.new(name, me))

RAMP = [(0, 238, 224, 184), (0.45, 236, 203, 126), (0.75, 222, 154, 58), (1.0, 188, 104, 26), (1.25, 138, 66, 17), (1.5, 74, 35, 13), (1.9, 24, 15, 10)]

def crust(d):
    keys = [r[0] for r in RAMP]
    return np.dstack([np.interp(d, keys, [r[i] for r in RAMP]) for i in (1, 2, 3)])

def food_stage():
    reset(720, 500, 56)
    ambient((0.55, 0.6, 0.75), 0.55)
    sun((38, -38, 0), 3.2, (1.0, 0.92, 0.8), 20)
    sun((-35, 45, 0), 0.7, (0.65, 0.75, 1.0), 40)
    camera((0, 0, 10), (0, 0, 0), ortho=3.6)

def fish_sprite(f, done, flash, name):
    food_stage()
    keep = (np.maximum(f.m, f.flash if flash else 0) > 0.3)
    h = np.maximum(f.h, f.flash*3.5*(noisemap(4)*0.6+0.7)) if flash else f.h
    local = done * (0.82 + 0.18*np.clip(f.h/30, 0, 1) + 0.22*f.edge - 0.24*f.groove
                    + (1-f.m)*0.3 + (noisemap(28)-0.5)*0.42 + (noisemap(7, 1)-0.5)*0.2 + (noisemap(2.5, 2)-0.5)*0.1)
    colors = crust(local) * (1 - f.pupil[..., None]*0.3)
    raw = float(smooth(0.8, 0.2, done))
    grid_mesh('fish', h, keep, colors, mat('crust', rough=0.52-raw*0.3, vcol=True, bump=0.55, bump_scale=28, sss=0.15))
    render(name)

def filling_sprite(f, kind):
    food_stage()
    rnd = random.Random(4 if kind == 'pat' else 9)
    def in_fill(x, y):
        return min(((x-186)/76)**2 + ((y-128)/40)**2, ((x-112)/34)**2 + ((y-128)/29)**2)
    wobble = noisemap(14)
    ell = np.minimum(np.sqrt(((XS-186)/76)**2 + ((YS-128)/40)**2), np.sqrt(((XS-112)/34)**2 + ((YS-128)/29)**2)) + (wobble-0.5)*0.35
    keep = ell < 1
    base = np.sqrt(np.clip(1-ell**2, 0, 1))
    if kind == 'pat':
        h = 8 + base*17 + noisemap(8)*5
        colors = np.dstack([60+noisemap(6)*50, 20+noisemap(6)*18, 22+noisemap(6)*12])
        grid_mesh('paste', h, keep, colors, mat('paste', rough=0.32, vcol=True, bump=0.8, bump_scale=18))
        skins = [mat('bean%d' % i, c, rough=0.25, coat=0.3, bump=0.25) for i, c in enumerate([(108, 38, 34), (84, 26, 28), (128, 52, 40)])]
        meshes = []
        for m in skins:
            bm = bmesh.new()
            bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1)
            me = bpy.data.meshes.new('bean')
            bm.to_mesh(me)
            bm.free()
            for p in me.polygons:
                p.use_smooth = True
            me.materials.append(m)
            meshes.append(me)
        placed = 0
        while placed < 230:
            x, y = rnd.uniform(78, 262), rnd.uniform(88, 170)
            q = in_fill(x, y)
            if q > 0.92:
                continue
            o = link(bpy.data.objects.new('b', meshes[rnd.randrange(3)]))
            z = 8 + math.sqrt(1-q)*17 + rnd.uniform(1, 4)
            o.location = ((x-W/2)*U, (H/2-y)*U, z*U)
            r = rnd.uniform(3.6, 6.2)*U
            o.scale = (r*1.35, r*0.95, r*0.75)
            o.rotation_euler = (rnd.uniform(-.5, .5), rnd.uniform(-.5, .5), rnd.uniform(0, 6.3))
            placed += 1
    else:
        swirl = np.sin(XS/15 + noisemap(34)*8 + YS/22)
        h = 8 + base**0.7*20 + swirl*2.6*base
        colors = np.dstack([250+0*XS, 196+swirl*12, 62+swirl*14])
        grid_mesh('cream', h, keep, colors, mat('cream', rough=0.22, vcol=True, sss=0.3, coat=0.4))
    render('fill-' + kind)

def batter_sprite(f, level, name):
    food_stage()
    spread = blur(f.m, int(14*S))
    reach = 1.02 - min(level/0.55, 1)*0.62 + (noisemap(22)-0.5)*0.22
    a = smooth(reach-0.02, reach+0.02, spread) * (f.m > 0.5)
    if level > 0.7:
        a = np.maximum(a, f.flash*min(1, (level-0.7)*3.3))
    soft = blur(a, int(6*S))
    h = soft*13 + (noisemap(9)-0.5)*1.2
    colors = np.dstack([243+(noisemap(12)-0.5)*14, 221+(noisemap(12)-0.5)*16, 164+(noisemap(12)-0.5)*22])
    grid_mesh('batter', h, a > 0.45, colors, mat('batter', rough=0.14, vcol=True, sss=0.25, coat=0.3, bump=0.06, bump_scale=9))
    render(name)

def iron_colors(oil_seed):
    oil = noisemap(40, oil_seed)
    grime = noisemap(9, oil_seed+1)
    return np.dstack([46+oil*26+grime*12, 42+oil*17+grime*10, 39+oil*9+grime*9])

def plate_sprite(f):
    food_stage()
    hole = blur(f.m, int(6*S))
    h = 2 - hole*20 - f.h*0.5*f.m
    keep = np.ones(XS.shape, bool)
    grid_mesh('plate', h, keep, iron_colors(1), mat('iron', rough=0.4, metal=0.75, vcol=True, bump=0.5, bump_scale=22))
    render('plate')

def lid_sprite(f):
    food_stage()
    def box(x0, y0, x1, y1, r):
        qx = np.abs(XS-(x0+x1)/2) - (x1-x0)/2 + r
        qy = np.abs(YS-(y0+y1)/2) - (y1-y0)/2 + r
        return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r
    sd = box(14, 14, W-14, H-14, 30)
    slab = np.sqrt(np.clip(-sd/10, 0, 1))
    swell = blur(f.m, int(5*S))
    ring = np.exp(-((box(30, 30, W-30, H-30, 20))/2.5)**2)
    h = slab*16 + swell*9 - f.groove*2.2 - ring*2
    for px, py in ((44, 44), (316, 44), (44, 206), (316, 206)):
        h = h + np.sqrt(np.clip(1-(np.hypot(XS-px, YS-py)/9)**2, 0, 1))*8
    grid_mesh('lid', h, sd < 0, iron_colors(5), mat('iron', rough=0.36, metal=0.8, vcol=True, bump=0.55, bump_scale=20))
    render('lid')

def food():
    f = Fish()
    for i, d in enumerate([0.0, 0.35, 0.55, 0.75, 0.9, 1.05, 1.2, 1.4, 1.65, 1.9]):
        fish_sprite(f, d, False, 'fish-%d' % i)
        fish_sprite(f, d, True, 'fishw-%d' % i)
    for i, lv in enumerate([0.14, 0.28, 0.42, 0.6, 1.1]):
        batter_sprite(f, lv, 'batter-%d' % i)
    filling_sprite(f, 'pat')
    filling_sprite(f, 'cream')
    plate_sprite(f)
    lid_sprite(f)

# ---------------------------------------------------------------- 도형
def obj_from_bm(bm, name, material, loc=(0, 0, 0), scale=(1, 1, 1), rot=(0, 0, 0), sub=0):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(material)
    o = link(bpy.data.objects.new(name, me))
    o.location, o.scale, o.rotation_euler = loc, scale, rot
    if sub:
        m = o.modifiers.new('s', 'SUBSURF')
        m.levels = m.render_levels = sub
    return o

def ball(material, loc, scale, rot=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1)
    return obj_from_bm(bm, 'ball', material, loc, scale, rot)

def box(material, loc, size, rot=(0, 0, 0), bevel=0.02):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    o = obj_from_bm(bm, 'box', material, loc, size, rot)
    if bevel:
        m = o.modifiers.new('b', 'BEVEL')
        m.width, m.segments = bevel, 3
    return o

def tube(material, pts, radius):
    cu = bpy.data.curves.new('t', 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = radius, 6, True
    sp = cu.splines.new('BEZIER')
    sp.bezier_points.add(len(pts)-1)
    for p, co in zip(sp.bezier_points, pts):
        p.co = co
        p.handle_left_type = p.handle_right_type = 'AUTO'
    cu.materials.append(material)
    return link(bpy.data.objects.new('t', cu))

def lathe(material, profile, loc=(0, 0, 0), sy=1.0, wrinkle=0.0):
    """profile: [(반지름, z)] 회전체"""
    n = 64
    bm = bmesh.new()
    rings = []
    for i in range(len(profile)-1):
        for t in np.linspace(0, 1, 8, endpoint=False):
            rings.append((profile[i][0]*(1-t)+profile[i+1][0]*t, profile[i][1]*(1-t)+profile[i+1][1]*t))
    rings.append(profile[-1])
    vs = []
    for r, z in rings:
        row = []
        for k in range(n):
            a = 2*math.pi*k/n
            q = r*(1 + wrinkle*mnoise.noise(Vector((math.cos(a)*2.5, math.sin(a)*2.5, z*5))))
            row.append(bm.verts.new((q*math.cos(a), q*math.sin(a)*sy, z)))
        vs.append(row)
    for a, b in zip(vs[:-1], vs[1:]):
        for k in range(n):
            bm.faces.new((a[k], a[(k+1) % n], b[(k+1) % n], b[k]))
    return obj_from_bm(bm, 'lathe', material, loc)

def people():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import types, people as cast
    names = groups[1:] if groups and groups[0] == 'people' else []
    cast.run(types.SimpleNamespace(**globals()), names)

# ---------------------------------------------------------------- 거리와 천막
def street():
    reset(1440, 480, 160, transparent=False)
    ambient((0.012, 0.02, 0.055), 1.0)
    rnd = random.Random(11)
    box(mat('road', (44, 46, 54), rough=0.28, bump=0.8, bump_scale=2), (0, 8, -0.1), (40, 30, 0.2), bevel=0)
    snow = mat('snow', (226, 232, 244), rough=0.7, bump=0.5, bump_scale=5)
    # 벽 밑에 쓸어 둔 눈 둔덕과 흩뿌린 눈가루
    for _ in range(900):
        x = rnd.uniform(-10, 10)
        edge = rnd.random() < 0.55
        y = rnd.uniform(8.6, 9.3) if edge else rnd.uniform(0.3, 8.6)
        r = rnd.uniform(0.12, 0.3) if edge else rnd.uniform(0.008, 0.035)
        ball(snow, (x, y, 0), (r*1.6, r, r*(0.6 if edge else 0.4)))
    wins = [mat('win%d' % i, c, emit=c, emit_strength=e) for i, (c, e) in enumerate([((255, 170, 90), 0.8), ((230, 190, 130), 0.45), ((120, 160, 240), 0.5), ((30, 34, 50), 0.0)])]
    walls = [mat('wall%d' % i, c, rough=0.9, bump=0.6, bump_scale=8) for i, c in enumerate([(84, 56, 50), (64, 62, 74), (96, 82, 70), (50, 56, 70)])]
    x = -12
    while x < 12:
        w, hgt = rnd.uniform(2.2, 3.6), rnd.uniform(3.6, 6)
        box(walls[rnd.randrange(4)], (x+w/2, 10, hgt/2), (w-0.08, 1, hgt), bevel=0)
        for ix in range(int(w/0.75)):
            for iz in range(1, int(hgt/0.9)):
                if rnd.random() < 0.6:
                    box(wins[rnd.choices(range(4), [3, 2, 1, 4])[0]], (x+0.45+ix*0.75, 9.45, 0.5+iz*0.85), (0.42, 0.06, 0.52), bevel=0)
        # 1층 가게: 불 켜진 진열창과 차양
        box(wins[1 if rnd.random() < 0.5 else 0], (x+w/2, 9.4, 0.68), (w*0.66, 0.08, 1.0), bevel=0)
        box(mat('awn', rnd.choice([(150, 40, 36), (36, 90, 80), (40, 60, 120)]), rough=0.7), (x+w/2, 9.05, 1.36), (w*0.8, 0.9, 0.08), (math.radians(-22), 0, 0))
        for k in range(4):
            box(walls[1], (x+w*0.17+k*w*0.22, 9.32, 0.68), (0.06, 0.06, 1.05), bevel=0)
        x += w
    pole = mat('pole', (30, 32, 36), rough=0.35, metal=0.9)
    bulb = mat('bulb', (255, 200, 120), emit=(255, 196, 110), emit_strength=26)
    for px, py in ((-4.6, 4.2), (5.4, 6.0)):
        tube(pole, [(px, py, 0), (px, py, 3.2), (px+0.5, py-0.2, 3.45)], 0.07)
        ball(bulb, (px+0.55, py-0.22, 3.36), (0.14, 0.14, 0.11))
        point((px+0.55, py-0.3, 3.15), 420, (1.0, 0.68, 0.38), 0.2)
    # 전구 줄
    pts = [(-9+i*1.5, 6.5, 2.9 - 0.35*(i % 2)) for i in range(13)]
    tube(pole, pts, 0.012)
    for i in range(72):
        t = i/6
        k = min(int(t), 11)
        u = t - k
        a, b = Vector(pts[k]), Vector(pts[k+1])
        p = a.lerp(b, u)
        ball(bulb, (p.x, p.y, p.z-0.09), (0.035, 0.035, 0.045))
    # 옆 어묵 손수레
    steel = mat('steel', (172, 178, 184), rough=0.3, metal=1.0, bump=0.15)
    red = mat('cart', (176, 44, 34), rough=0.55)
    box(steel, (4.2, 3.4, 0.62), (1.9, 0.8, 0.55))
    box(red, (4.2, 3.4, 1.95), (2.2, 1.0, 0.3))
    for dx in (-0.95, 0.95):
        tube(pole, [(4.2+dx, 3.0, 0.8), (4.2+dx, 3.0, 1.85)], 0.035)
        ball(pole, (4.2+dx*0.75, 2.98, 0.2), (0.2, 0.08, 0.2))
    for i in range(14):
        tube(mat('stick', (210, 176, 120), rough=0.6), [(3.5+i*0.1, 3.2, 0.85), (3.45+i*0.11, 3.05, 1.3)], 0.014)
        ball(mat('odeng', (214, 150, 74), rough=0.4), (3.5+i*0.1, 3.15, 1.02), (0.05, 0.04, 0.12))
    point((4.2, 2.7, 1.65), 60, (1.0, 0.72, 0.45), 0.2)
    point((0, 0.5, 3.2), 190, (1.0, 0.66, 0.36), 0.5)
    sun((50, 0, -30), 0.25, (0.5, 0.65, 1.0))
    flake = mat('flake', (240, 244, 255), emit=(240, 244, 255), emit_strength=0.7)
    for _ in range(420):
        r = rnd.uniform(0.006, 0.016)
        ball(flake, (rnd.uniform(-6, 6), rnd.uniform(-1, 7), rnd.uniform(0, 4)), (r, r, r))
    camera((0, -7.0, 1.55), (0, 4, 1.35), lens=42, dof=9.5, fstop=0.55)
    render('street')

def tarp():
    reset(900, 1200, 128, transparent=False)
    ambient((0.05, 0.06, 0.1), 1.0)
    nx, nz = 260, 340
    xs, zs = np.linspace(-2.4, 2.4, nx), np.linspace(-3.2, 3.2, nz)
    bm = bmesh.new()
    grid = []
    for z in zs:
        row = []
        for x in xs:
            droop = (3.2 - z)/6.4
            y = 0.16*math.sin(x*6.2 + math.sin(z*0.7)*1.2)*(0.3+droop) + 0.07*mnoise.noise(Vector((x*2.2, z*1.1, 0))) + 0.03*mnoise.noise(Vector((x*7, z*4, 2)))
            row.append(bm.verts.new((x, y, z)))
        grid.append(row)
    orange = mat('pvc', (222, 92, 16), rough=0.33, bump=0.25, bump_scale=40, coat=0.3, emit=(160, 58, 6), emit_strength=0.22)
    clear = mat('clear', (120, 140, 170), rough=0.12, emit=(52, 62, 96), emit_strength=0.8, bump=0.3, bump_scale=3)
    me_mats = [orange, clear]
    for j in range(nz-1):
        for i in range(nx-1):
            f = bm.faces.new((grid[j][i], grid[j][i+1], grid[j+1][i+1], grid[j+1][i]))
            x, z = xs[i], zs[j]
            f.material_index = 1 if (0.25 < abs(x) < 1.75 and 0.55 < z < 1.75) else 0
            f.smooth = True
    me = bpy.data.meshes.new('tarp')
    bm.to_mesh(me)
    bm.free()
    for m in me_mats:
        me.materials.append(m)
    link(bpy.data.objects.new('tarp', me))
    seam = mat('seam', (30, 24, 22), rough=0.5)
    steel = mat('eyelet', (190, 194, 198), rough=0.25, metal=1.0)
    tube(seam, [(0, -0.26, z) for z in np.linspace(3.2, -3.2, 9)], 0.028)
    for sx in (-1, 1):
        a, b, c, d = 0.25, 1.75, 0.55, 1.75
        tube(seam, [(sx*a, -0.24, c), (sx*(a+b)/2, -0.24, c), (sx*b, -0.24, c)], 0.022)
        tube(seam, [(sx*a, -0.24, d), (sx*(a+b)/2, -0.24, d), (sx*b, -0.24, d)], 0.022)
        for edge in (a, b):
            tube(seam, [(sx*edge, -0.24, c), (sx*edge, -0.24, d)], 0.022)
    for x in np.linspace(-2.1, 2.1, 9):
        ball(steel, (x, -0.24, -2.3), (0.06, 0.03, 0.06))
    box(seam, (0, -0.1, 2.62), (5.2, 0.2, 0.09))
    point((-1.6, -2.2, 2.2), 130, (1.0, 0.72, 0.44), 0.5)
    point((1.9, -2.0, -0.8), 45, (0.55, 0.7, 1.0), 0.6)
    camera((0, -8.2, 0), (0, 0, 0), lens=62)
    render('tarp')

groups = sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
for name, fn in (('food', food), ('people', people), ('street', street), ('tarp', tarp)):
    if not groups or name in groups:
        fn()
print('DONE')
