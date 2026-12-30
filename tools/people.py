# 인물 렌더: MPFB(MakeHuman) 인체 + CC0 에셋 + 겨울 소품.
# 실행: blender -b -P tools/render.py -- people [이름 ...]
# 준비: Blender 확장 mpfb 설치, makehuman_system_assets 를 MPFB 사용자 데이터 폴더에 풀기.
import bpy, bmesh, math, os, random
from mathutils import Vector

R = None  # render.py 의 공통 함수(reset, mat, tube ...)

def mpfb():
    bpy.ops.preferences.addon_enable(module='bl_ext.blender_org.mpfb')
    from bl_ext.blender_org.mpfb.services.humanservice import HumanService
    from bl_ext.blender_org.mpfb.services.targetservice import TargetService
    from bl_ext.blender_org.mpfb.services.locationservice import LocationService
    return HumanService, TargetService, LocationService

def world_mesh(obj):
    """모디파이어와 셰이프키를 적용한 월드 좌표 메시"""
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg), depsgraph=dg)
    me.transform(obj.matrix_world)
    return me

def group_center(obj, name):
    gi = obj.vertex_groups[name].index
    dg = bpy.context.evaluated_depsgraph_get()
    base = obj.data
    keys = base.shape_keys
    pts = []
    mix = None
    if keys:
        mix = obj.shape_key_add(name='tmp-mix', from_mix=True)
    for v in base.vertices:
        if any(g.group == gi and g.weight > 0.5 for g in v.groups):
            pts.append(obj.matrix_world @ (mix.data[v.index].co if mix else v.co))
    if mix:
        obj.shape_key_remove(mix)
    return sum(pts, Vector()) / len(pts)

def shell(source, keep, offset, material, name, thick=0.006, cuts=(), quilt=0.0):
    """source 메시에서 keep(co) 인 면만 떼어 법선 방향으로 띄운 옷/모자"""
    me = world_mesh(source)
    bm = bmesh.new()
    bm.from_mesh(me)
    # 경계가 톱니가 되지 않게 평면으로 먼저 자른다. cuts: (축 0=x 1=y 2=z, 값)
    for axis, value in cuts:
        co, no = Vector(), Vector()
        co[axis], no[axis] = value, 1
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=co, plane_no=no)
    bm.normal_update()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if not keep(f.calc_center_median())], context='FACES')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    for v in bm.verts:
        # quilt: 패딩 누빔 골
        v.co += v.normal * (offset + quilt * (abs(math.sin(v.co.z * 52)) ** 0.35 - 1))
    out = bpy.data.meshes.new(name)
    bm.to_mesh(out)
    bm.free()
    out.materials.clear()
    out.materials.append(material)
    for p in out.polygons:
        p.use_smooth = True
        p.material_index = 0
    o = R.link(bpy.data.objects.new(name, out))
    s = o.modifiers.new('solid', 'SOLIDIFY')
    s.thickness, s.offset = thick, 1
    o.modifiers.new('sub', 'SUBSURF').render_levels = 2
    return o

def recolor(obj, rgb, keep=0.35):
    """옷 텍스처의 주름은 남기고 색만 바꾼다"""
    for m in obj.data.materials:
        nt = m.node_tree
        b = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if not b:
            continue
        sock = b.inputs['Base Color']
        mix = nt.nodes.new('ShaderNodeMix')
        mix.data_type, mix.blend_type = 'RGBA', 'MULTIPLY'
        mix.inputs[0].default_value = 1.0
        bw = nt.nodes.new('ShaderNodeRGBToBW')
        ramp = nt.nodes.new('ShaderNodeMapRange')
        ramp.inputs['To Min'].default_value = 1 - keep
        ramp.inputs['To Max'].default_value = 1 + keep
        if sock.links:
            nt.links.new(sock.links[0].from_socket, bw.inputs[0])
        nt.links.new(bw.outputs[0], ramp.inputs['Value'])
        nt.links.new(ramp.outputs[0], mix.inputs[6])
        mix.inputs[7].default_value = (*R.lin(rgb), 1)
        nt.links.new(mix.outputs[2], sock)
        b.inputs['Roughness'].default_value = 0.85

def coat(neck, rgb, bulk=1.0):
    """누빔 패딩: 몸과 별개로 만든 몸통 + 소매 + 선 깃 + 지퍼"""
    cloth = R.mat('padding', rgb, rough=0.55, bump=0.4, bump_scale=480)
    profile = [(0.0, -0.78), (0.2, -0.7), (0.195, -0.45), (0.215, -0.2), (0.205, -0.115), (0.15, -0.06), (0.085, -0.028), (0.06, -0.02)]
    groove = lambda z: 1 - 0.07 * (1 - abs(math.sin(z * 46)) ** 0.3)
    n = 96
    bm = bmesh.new()
    rows = []
    for (r0, z0), (r1, z1) in zip(profile[:-1], profile[1:]):
        for i in range(24):
            t = i / 24
            r, z = r0 + (r1 - r0) * t, z0 + (z1 - z0) * t
            g = groove(z) if z < -0.09 else 1
            rows.append([bm.verts.new((r * bulk * g * math.cos(a), neck.y + 0.012 + r * bulk * g * math.sin(a) * 0.68, neck.z + z))
                         for a in [k * 2 * math.pi / n for k in range(n)]])
    for a, b in zip(rows[:-1], rows[1:]):
        for k in range(n):
            bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))
    body = R.obj_from_bm(bm, 'coat', cloth)
    for sx in (-1, 1):
        start, end = Vector((sx * 0.175 * bulk, neck.y + 0.015, neck.z - 0.13)), Vector((sx * 0.265 * bulk, neck.y, neck.z - 0.62))
        for i in range(14):  # 겹친 타원구로 누빔 소매
            R.ball(cloth, start.lerp(end, i / 13), (0.062 * bulk, 0.066 * bulk, 0.05))
    R.lathe(cloth, [(0.095, -0.055), (0.078, -0.015), (0.072, 0.018), (0.066, 0.026)], loc=(0, neck.y, neck.z), sy=0.95)
    zipper = R.mat('zip', (36, 34, 36), rough=0.3, metal=0.6)
    R.tube(zipper, [(0, neck.y - 0.052, neck.z - 0.03), (0, neck.y - 0.112 * bulk, neck.z - 0.1), (0, neck.y - 0.14 * bulk, neck.z - 0.2), (0, neck.y - 0.135 * bulk, neck.z - 0.5)], 0.004)
    return body

def person(c):
    R.reset(480, 520, 96)
    HumanService, TargetService, LocationService = mpfb()
    data = LocationService.get_user_data()
    asset = lambda *p: os.path.join(data, *p)
    male = c['sex'] == 'm'
    macro = TargetService.get_default_macro_info_dict()
    macro.update(gender=1.0 if male else 0.0, age=c['age'], weight=c.get('weight', 0.5), muscle=c.get('muscle', 0.5), height=0.5, proportions=0.6)
    macro['race'] = {'asian': 1.0, 'african': 0.0, 'caucasian': 0.0}
    body = HumanService.create_human(macro_detail_dict=macro, scale=0.1)

    targets = os.path.join(os.path.dirname(LocationService.get_mpfb_data()), 'data', 'targets')
    def target(folder, name, w):
        TargetService.load_target(body, os.path.join(targets, folder, name + '.target.gz'), weight=w, name=name)
    for folder, name, w in c.get('face', []):
        target(folder, name, w)

    age = 'old' if c['age'] > 0.75 else 'middleage' if c['age'] > 0.56 else 'young'
    skin = f"{age}_asian_{'male' if male else 'female'}"
    HumanService.set_character_skin(asset('skins', skin, skin + '.mhmat'), body, skin_type='MAKESKIN')

    def add(kind, folder, name, material='MAKESKIN'):
        return HumanService.add_mhclo_asset(asset(folder, name, name + '.mhclo'), body, asset_type=kind, subdiv_levels=1, material_type=material)
    padding = None
    if c.get('padding'):
        bpy.context.view_layer.update()
        neck_at = group_center(body, 'joint-neck')
        padding = coat(neck_at, c['coat'], 1.0 + max(0, c.get('weight', 0.5) - 0.5) * 0.35)
        # 옷 속의 몸은 렌더에서 뺀다
        head_only = body.vertex_groups.new(name='head-only')
        mix = body.shape_key_add(name='tmp-mix', from_mix=True)  # 체형이 적용된 좌표
        at = [(v.index, body.matrix_world @ mix.data[v.index].co) for v in body.data.vertices]
        head_only.add([i for i, co in at if co.z > neck_at.z - 0.012 and abs(co.x) < 0.085], 1.0, 'REPLACE')
        body.shape_key_remove(mix)
        m = body.modifiers.new('neck-up', 'MASK')
        m.vertex_group = 'head-only'
    add('Eyes', 'eyes', 'high-poly')
    add('Eyebrows', 'eyebrows', c.get('brow', 'eyebrow001'))
    add('Eyelashes', 'eyelashes', 'eyelashes01')
    suit = None
    if not padding:
        suit = add('Clothes', 'clothes', c['clothes'])
        recolor(suit, c['coat'])
    hair = add('Hair', 'hair', c['hair']) if c.get('hair') else None
    if hair and c.get('hair_color'):
        recolor(hair, c['hair_color'], 0.6)

    bpy.context.view_layer.update()
    neck = group_center(body, 'joint-neck')
    head = group_center(body, 'joint-head')
    eye = group_center(body, 'joint-l-eye')

    knit = lambda rgb: R.mat('knit', rgb, rough=0.95, bump=1.0, bump_scale=220)
    hat = c.get('hat')
    if hat in ('beanie', 'band'):
        def scalp(co):
            if hat == 'band':
                return eye.z + 0.043 < co.z < eye.z + 0.078 and abs(co.x) < 0.12
            return co.z > eye.z + 0.046 and abs(co.x) < 0.12
        lines = (0.043, 0.078) if hat == 'band' else (0.046,)
        shell(body, scalp, 0.016 if hat == 'beanie' else 0.012, knit(c['hat_color']), hat, cuts=[(2, eye.z + v) for v in lines])
        if hat == 'beanie':
            top = max((v.co for v in world_mesh(body).vertices if abs(v.co.x) < 0.02), key=lambda v: v.z)
            R.ball(knit(c['hat_color']), (0, top.y, top.z + 0.045), (0.032, 0.032, 0.032))
    if hat == 'officer':
        top = max(v.co.z for v in world_mesh(body).vertices)
        cz, cy = eye.z + 0.05, head.y + 0.005
        navy = R.mat('cap', c['hat_color'], rough=0.6, bump=0.3, bump_scale=200)
        cap = R.lathe(navy, [(0.094, cz), (0.098, cz + 0.035), (0.122, cz + 0.065), (0.1, top + 0.03), (0.001, top + 0.035)], loc=(0, cy, 0), sy=1.05)
        R.lathe(R.mat('bandc', (18, 18, 22), rough=0.35), [(0.096, cz), (0.1, cz + 0.028)], loc=(0, cy, 0), sy=1.06)
        R.ball(R.mat('brim', (14, 14, 18), rough=0.15, coat=0.8), (0, cy - 0.1, cz + 0.002), (0.075, 0.05, 0.006), (math.radians(16), 0, 0))
        R.ball(R.mat('badge', (230, 190, 90), rough=0.25, metal=1.0), (0, cy - 0.112, cz + 0.047), (0.014, 0.006, 0.018))
    if c.get('vest'):
        chest = neck.z
        vest = R.mat('vest', (205, 225, 35), rough=0.7, bump=0.15, bump_scale=300)
        sides = [(0, -0.155), (0, -0.15), (0, -0.045), (0, 0.045), (0, 0.15), (0, 0.155)]
        shell(suit, lambda co: chest - 0.45 < co.z < chest - 0.045 and 0.045 < abs(co.x) < 0.15, 0.012, vest, 'vest', cuts=sides + [(2, chest - 0.45), (2, chest - 0.045)])
        refl = R.mat('refl', (215, 218, 222), rough=0.25, metal=0.8, emit=(200, 205, 210), emit_strength=0.3)
        shell(suit, lambda co: chest - 0.27 < co.z < chest - 0.22 and 0.045 < abs(co.x) < 0.15, 0.022, refl, 'refl', cuts=sides + [(2, chest - 0.27), (2, chest - 0.22)])
    if c.get('apron'):
        ap = R.mat('apron', c['apron'], rough=0.85, bump=0.5, bump_scale=200)
        shell(padding or suit, lambda co: co.z < neck.z - 0.14 and abs(co.x) < 0.13 and co.y < neck.y, 0.014, ap, 'apron', cuts=[(0, -0.13), (0, 0.13), (2, neck.z - 0.14)])
    if c.get('scarf'):
        m = knit(c['scarf'])
        rnd = random.Random(5)
        for i, (dz, rx) in enumerate(((0.012, 0.082), (-0.028, 0.092))):
            ring = [(rx * math.cos(t), neck.y - 0.005 + rx * 0.95 * math.sin(t), neck.z + dz + 0.022 * math.sin(t) + rnd.uniform(-0.006, 0.006))
                    for t in [k * 2 * math.pi / 12 for k in range(13)]]
            R.tube(m, ring, 0.03)
        R.tube(m, [(0.04, neck.y - 0.1, neck.z - 0.02), (0.07, neck.y - 0.15, neck.z - 0.14), (0.072, neck.y - 0.155, neck.z - 0.3)], 0.032)
    if c.get('glasses'):
        fr = R.mat('frame', (30, 26, 24), rough=0.25, metal=0.7)
        y = eye.y - 0.033
        for sx in (-1, 1):
            ex = sx * abs(eye.x)
            R.tube(fr, [(ex + 0.026 * math.cos(t), y, eye.z + 0.019 * math.sin(t)) for t in [k * math.pi / 8 for k in range(17)]], 0.0017)
            R.tube(fr, [(ex + sx * 0.026, y, eye.z), (sx * 0.082, eye.y + 0.06, eye.z + 0.004)], 0.0017)
        R.tube(fr, [(-abs(eye.x) + 0.026, y, eye.z + 0.006), (0, y - 0.008, eye.z + 0.01), (abs(eye.x) - 0.026, y, eye.z + 0.006)], 0.0017)

    R.ambient((0.3, 0.38, 0.6), 0.5)
    R.sun((60, 0, 35), 2.6, (1.0, 0.84, 0.66), 30)
    R.sun((65, 0, -75), 1.2, (0.55, 0.7, 1.0), 30)
    R.point((0.35, 0.35, eye.z + 0.2), 9, (1.0, 0.7, 0.4), 0.1)
    aim = (0, neck.y, eye.z - 0.11)
    R.camera((0.12, aim[1] - 2.2, eye.z - 0.03), aim, lens=150)
    R.render('p-' + c['name'])

ANGRY = [('eyebrows', 'eyebrows-angle-down', 1.0), ('eyebrows', 'eyebrows-trans-down', 0.7), ('mouth', 'mouth-angles-down', 1.0)]
CALM = [('mouth', 'mouth-angles-up', 1.0), ('mouth', 'mouth-trans-up', 0.3), ('eyebrows', 'eyebrows-trans-up', 0.6)]

CUSTOMERS = [
    dict(sex='m', age=0.5, coat=(58, 92, 138), hair='short02', scarf=(188, 58, 46), glasses=True),
    dict(sex='f', age=0.48, coat=(142, 54, 74), hair='long01', scarf=(226, 216, 196), hat='beanie', hat_color=(212, 160, 50)),
    dict(sex='m', age=0.44, coat=(58, 104, 82), hair='short04', scarf=(70, 132, 150)),
    dict(sex='f', age=0.82, coat=(98, 84, 112), hair='ponytail01', hair_color=(196, 192, 188), scarf=(148, 98, 66)),
    dict(sex='f', age=0.46, coat=(184, 130, 60), hair='ponytail01', hat='beanie', hat_color=(62, 86, 140), scarf=(200, 188, 168)),
    dict(sex='m', age=0.6, coat=(72, 74, 82), hair='short04', scarf=(110, 74, 146), hat='beanie', hat_color=(164, 54, 50)),
]
CUSTOMERS = [dict(c, padding=True) for c in CUSTOMERS]

def cast():
    out = []
    for i, c in enumerate(CUSTOMERS):
        out.append(dict(c, name='c%d' % i, face=CALM))
        out.append(dict(c, name='c%d-mad' % i, face=ANGRY))
    out.append(dict(name='jinsang', sex='m', age=0.72, weight=0.95, padding=True, coat=(112, 100, 70), brow='eyebrow010',
                    face=ANGRY + [('mouth', 'mouth-lowerlip-middle-down', 1.0)]))
    out.append(dict(name='officer', sex='m', age=0.54, clothes='male_elegantsuit01', coat=(34, 50, 88), hair='short02', hat='officer',
                    hat_color=(26, 36, 66), vest=True, face=[('eyebrows', 'eyebrows-angle-down', 0.4), ('mouth', 'mouth-angles-down', 0.35)]))
    out.append(dict(name='bully', sex='m', age=0.7, weight=0.85, muscle=0.95, padding=True, coat=(124, 60, 48), hair='short01',
                    hair_color=(92, 90, 88), hat='band', hat_color=(232, 228, 216), apron=(36, 48, 56), scarf=(70, 72, 78), face=ANGRY))
    return out

def run(common, names=()):
    global R
    R = common
    for c in cast():
        if not names or c['name'] in names:
            person(c)
