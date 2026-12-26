# -*- coding: utf-8 -*-
"""模拟网易引擎，核对事件注册、热源、砧板调味、烤制与常规合成。"""
from __future__ import print_function
from copy import deepcopy
from types import ModuleType
import sys, json, glob, os
import bdtest

bdtest.setup()
from arrisFarmersDelightScripts.Api import ExtensionApi
from arrisFarmersDelightScripts.Api.ExtensionApi import getExtensionApi, Devices, Events
from arrisFarmersDelightScripts.Shared.Rules.HandsOn import ItemData
# 使用前置实测的背包物品格式，覆盖空字段、旧版别名和显示属性。
sys.path.append(bdtest.dependency('BD_FD_DIR', 'arrisFarmersDelight', 'tests', 'engineitem.py'))
from engineitem import read as engine_item

def mock(name):
    obj = sys.modules[name] = ModuleType(name)
    if '.' in name:
        parent, sub = name.rsplit('.',1)
        setattr(sys.modules[parent],sub,obj)
    return obj

class Native(object):
    def __init__(self,*a):
        self.listeners = {}
    def ListenForEvent(self, ns, system, event, obj, cb):
        k=ns,system,event
        assert k not in self.listeners
        self.listeners[k]=(obj,cb)
    def UnListenForEvent(self, ns, system, event, obj, cb):
        assert self.listeners.pop((ns,system,event)) == (obj,cb)

class World(object):
    def __init__(self):
        self.hand=None
        self.inv={}
        self.ui={}
        self.data={}
        self.fail=False
        self.timers=[]
        self.dim=2
        self.creative=False
        self.block='minecraft:campfire'
        self.states={}
        self.lower='minecraft:fire'
        self.events=[]
        self.attrs={}
        self.carved=False
        self.tips=[]
        self.ItemPosType=type('ItemPosType',(),dict(INVENTORY=1,CARRIED=2,OFFHAND=3))
        self.PlayerUISlot=type('PlayerUISlot',(),dict(('Crafting3x3Input%s'%i,i) for i in range(1,10)))
        self.ContainerType=type('ContainerType',(),dict(WORKBENCH=1,INVENTORY=2))
    def GetBlockNew(self,pos,dim):
        assert dim==2 and pos[0]==1 and pos[2]==-2
        return {'name':self.block if pos[1]==20 else self.lower}
    def GetBlockStates(self,pos,dim):
        return self.states
    def CheckChunkState(self,dim,pos):
        return pos==(1,21,-2) and dim==2
    def GetEntityDimensionId(self):
        return self.dim
    def GetPlayerItem(self,kind,slot,data):
        return deepcopy(self.hand if kind==2 else self.inv.get(slot))
    def SetEntityItem(self,kind,item,slot):
        assert kind==2
        if self.fail: return False
        self.hand=deepcopy(item)
        return True
    def GetPlayerUIItem(self,p,slot,data):return deepcopy(self.ui.get(slot))
    def SetPlayerUIItem(self,p,slot,v,unused):
        self.ui[slot]=v
        return True
    def SetPlayerAllItems(self,entries):
        for key,val in entries.items():
            self.inv[key[1]]=val
        return {key:True for key in entries}
    def SetCustomName(self,item,name):
        item.setdefault('userData',{})['customName']=name
    def AddTimer(self,t,fn,*args):
        self.timers.append((t,fn,args))
    def drain(self):
        while self.timers:
            t,fn,args=self.timers.pop(0)
            fn(*args)
    def GetBlockEntityData(self,dim,pos):return self.data
    def GetPlayerGameType(self,p):return int(self.creative)
    def SetOneTipMessage(self,p,x):self.tips.append(x)
    def BroadcastToAllClient(self,k,v):self.events.append((k,v))
    def GetAttr(self,k):return self.attrs.get(k)
    def SetAttr(self,k,v):self.attrs[k]=v
    def AddBlockItemListenForUseEvent(self,b):return True
    def GetUserDataInEvent(self,k):pass
    def __getattr__(self,name):
        if name.startswith('Create'):return lambda *a:self
        raise AttributeError(name)


class StoveWorld(World):
    """只允许写炉灶正上方的一格。只有原版营火可以原地换成带火的架子。"""
    base = (1, 20, -2)
    target = (1, 21, -2)

    def reset_stove(self, stove='arris:stove', count=2):
        World.__init__(self)
        self.block = stove
        self.above = 'minecraft:air'
        self.hand = item(b.GRILL, count, userData={'label': 'test'})
        self.on_place = None
        self.may_place = True
        self.write_ok = True
        self.writes = []
        self.yaw = 0
        self.holiday = False

    def GetBlockNew(self, pos, dim):
        if pos == self.target and hasattr(self, 'above'):
            assert dim == self.dim
            return {'name': self.above} if self.above else None
        return World.GetBlockNew(self, pos, dim)

    def GetRot(self):
        return (0, self.yaw)

    def GetPos(self):
        return (1.5, 20, -5)

    def GetTime(self):
        return 6000  # 固定白天，烤串进度仍然每刻更新。

    def GetCurrentDimension(self):
        return self.dim

    def PlayCustomMusic(self, name, pos, volume, pitch, loop, entity):
        assert isinstance(pos, tuple) and volume > 0 and pitch > 0 and not loop
        self.sounds.append((name, pos))
        return getattr(self, 'audio_result', 'sound-id')

    def Create(self, name, pos):
        self.particles.append((name, pos))

    def GetGameRulesInfoServer(self):
        return {'option_info': {'experimental_holiday': self.holiday}}

    def MayPlace(self, name, pos, face, dim):
        assert (name, pos, face, dim) == (b.GRILL, self.target, 1, self.dim)
        return self.may_place

    def SetBlockNew(self, pos, block, handling, dim):
        if pos == self.base:
            assert self.block == 'minecraft:campfire' and block['name'] == b.GRILL_LIT
            self.block = block['name']
            return True
        assert (pos, dim) == (self.target, self.dim)
        self.writes.append((block, handling))
        if not self.write_ok or (handling == 2 and self.above != 'minecraft:air'):
            return False
        self.above = block['name']
        if self.above == b.GRILL and self.on_place:
            self.on_place()
        return True

    def click(self, event, **changes):
        args = dict(blockName=self.block, dimensionId=2, x=1, y=20, z=-2, face=1,
                    itemDict=deepcopy(self.hand))
        args['entityId' if event == 'ServerItemUseOnEvent' else 'playerId'] = 'x'
        args.update(changes)
        system.listeners['Minecraft', 'Engine', event][1](args)
        return args


w=StoveWorld()
mock('mod')
for side in ('server','client'):
    mock('mod.'+side)
    api=mock('mod.'+side+'.extra'+side.capitalize()+'Api')
    api.GetServerSystemCls=api.GetClientSystemCls=lambda:Native
    api.GetEngineCompFactory=api.GetSystem=api.GetMinecraftEnum=lambda *a:w
    api.GetEngineNamespace=lambda:'Minecraft'
    api.GetEngineSystemName=lambda:'Engine'
    api.GetLevelId=lambda:1
    if side == 'client':
        api.GetLocalPlayerId=lambda:'x'
import arrisFarmersDelightScripts.Server.Helpers
e=mock('arrisFarmersDelightScripts.Server.Helpers.Engine')
e.compFactory=w
e.levelId=1
e.GetBlockEntityData=w.GetBlockEntityData
e.GetBlockName=lambda pos,dim:w.GetBlockNew(pos,dim)['name']
mock('arrisFarmersDelightScripts.Server.Helpers.Fx').ToAllPlayerBlockMolang=None
from arrisFarmersDelightScripts.Server.Helpers.Heat import IsHeatedAt
from barbequesDelightScripts import Server as b, Client as c, serverUtils
serverUtils.ITEM_TEST_LOG_ENABLED=False
ext=getExtensionApi('server')
assert ext.hostVersion >= (1, 0, 7) and ext.apiVersion == 1
def view(pos,dim):
    assert pos==(1,21,-2) and dim==2
    raw=w.data.get('cuttingDict')
    return dict(block='arris:cutting_board',carved=w.carved,item=ItemData.restored(raw) if raw else None)
Devices.provide(view=view,heated=IsHeatedAt)
ready=(Events.EXTENSION_API_NAMESPACE,Events.EXTENSION_API_SYSTEM_NAME,Events.SERVER_EXTENSION_API_READY_EVENT)
count=[]
registration=ext.registerRemainder
def reg(item,rem):
    count.append(item)
    return registration(item,rem)
ext.registerRemainder=reg
client=c.BarbequesDelightClientSystem('bd','c')
assert len(client.listeners)==7
client.Destroy()
assert not client.listeners
system=b.BarbequesDelightServerSystem('bd','s')
s=system.service
p=(1,21,-2)
heat=lambda:s.heat_sources.is_heated(2,p,b.GRILL)
assert heat()
w.states={'extinguished':True}
assert not heat()
assert ready in system.listeners
for _ in range(2):
    system.listeners[ready][1]({'extension':ext,'side':'server','apiVersion':1})
    system.Update()
assert len(count)==len(set(count))==31
items={}
for path in glob.glob(os.path.join(os.path.dirname(b.__file__),'../netease_items_beh/*.json')):
    item=json.loads(open(path,'rb').read().decode('utf-8-sig'))['minecraft:item']
    name=item['description']['identifier']
    items[name]=item
    assert ext.remainderOf(str(name))==item['components'].get('minecraft:food',{}).get('using_converts_to')
assert items, 'No item JSON files found'
assert not heat()
w.states={'extinguished':False}
assert heat()
w.block='minecraft:hopper'
assert heat()
w.lower='minecraft:air'
assert not heat()
w.block='example:future'
assert not heat()
assert ext.registerHeatSource(w.block)['ok']
assert heat()
w.block='minecraft:air'
assert not heat() and s.heat_sources.is_heated(2,p,b.GRILL_LIT)
print('OK lifecycle/repeated ready, %s item returns, FD heat incl. deferred registration'%len(items))

def item(name,n=1,**kw):
    return dict(count=n,newItemName=name,newAuxValue=0,**kw)


def check_late_load():
    joined = ('Minecraft', 'Engine', 'ClientLoadAddonsFinishServerEvent')
    late = b.BarbequesDelightServerSystem('bd', 'late')
    imports = []
    def importer(name):
        if name == ExtensionApi.__name__:
            imports.append(name)
            if len(imports) == 1:
                raise ImportError(name)
            return ExtensionApi
        return None
    w.reset_stove()
    b.serverApi.ImportModule = importer
    try:
        late.Update()
        system.listeners[joined][1]({})
        assert not imports
        notify = late.listeners[joined][1]
        notify({})
        assert not late.service.extension
        assert not late.service.heat_sources.is_heated(2, p, b.GRILL)
        notify({})
        assert late.service.extension is ext and late.service.cutting_board.view
        assert late.service.heat_sources.is_heated(2, p, b.GRILL)
        notify({})
        late.listeners[ready][1]({'extension': ext})
        assert len(imports) == 2 and count[31:] == count[:31]
    finally:
        late.Destroy()
        del b.serverApi.ImportModule


check_late_load()
print('OK missed ready, missing API, join recovery and repeated notifications')


def check_stove():
    use_item, use_block = 'ServerItemUseOnEvent', 'ServerBlockUseEvent'
    for first, second in ((use_item, use_block), (use_block, use_item)):
        for stove in ('arris:stove', 'arris:stove_extinguish'):
            w.reset_stove(stove)
            before = deepcopy(w.hand)
            a = w.click(first)
            assert a.get('ret' if first == use_item else 'cancel'), first
            assert w.block == stove and w.above == b.GRILL
            assert w.hand == dict(before, count=1) and len(w.writes) == 1
            assert heat() == (stove == 'arris:stove')
            a = w.click(second, itemDict=before)
            assert a.get('ret' if second == use_item else 'cancel')
            w.drain()
            w.click(first)
            assert w.hand['count'] == 1 and len(w.writes) == 1
            w.block = 'arris:stove_extinguish'
            assert not heat()
            w.block = 'arris:stove'
            assert heat()

    for yaw, aux in ((0, 2), (90, 3), (180, 0), (-90, 1)):
        for holiday in (False, True):
            w.reset_stove(count=1)
            w.yaw, w.holiday = yaw, holiday
            w.click(use_block, itemDict=None)
            assert w.hand is None
            assert w.writes == [({'name': b.GRILL, 'aux': aux * (4 if holiday else 1)}, 2)]

    w.reset_stove()
    w.creative = True
    w.click(use_item)
    assert w.above == b.GRILL and w.hand['count'] == 2

    w.reset_stove(count=1)
    last = deepcopy(w.hand)
    w.click(use_block)
    assert w.click(use_item, itemDict=last)['ret']
    assert w.hand is None and len(w.writes) == 1 and len(w.events) == 1

    for key, value in (('above', 'minecraft:stone'), ('above', 'minecraft:water'),
                       ('above', None), ('dim', 1), ('block', 'minecraft:air'),
                       ('may_place', False), ('write_ok', False), ('fail', True)):
        w.reset_stove()
        setattr(w, key, value)
        before = deepcopy((w.block, w.above, w.hand))
        w.click(use_item, blockName='arris:stove')
        assert (w.block, w.above, w.hand) == before and not w.events, key
        if key == 'fail':
            assert w.writes[-1] == ({'name': 'minecraft:air'}, 0)

    # 放置触发的同步回调换手、改方块时，不扣新物品，不删别的方块。
    w.reset_stove()
    w.on_place = lambda: setattr(w, 'hand', item('minecraft:stick'))
    w.click(use_block)
    assert w.hand == item('minecraft:stick') and w.above == 'minecraft:air' and not w.events
    w.reset_stove()
    w.on_place = lambda: setattr(w, 'above', 'minecraft:stone')
    w.click(use_item)
    assert w.above == 'minecraft:stone' and w.hand['count'] == 2 and not w.events

    for event in (use_item, use_block):
        w.reset_stove()
        w.click(event, **{'ret' if event == use_item else 'cancel': True})
        for face in (0, 2, 3, 4, 5, None):
            a = w.click(event, face=face)
            assert 'cancel' not in a and 'ret' not in a
        for hand in (None, item('minecraft:iron_shovel'), item('minecraft:flint_and_steel'),
                     item('minecraft:beef'), item(b.GRILL_LIT)):
            w.hand = hand
            a = w.click(event)
            assert 'cancel' not in a and 'ret' not in a and w.hand == hand
        w.click(event, itemDict=item(b.GRILL))
        assert not w.writes and not w.attrs and w.hand == item(b.GRILL_LIT)

    w.reset_stove('minecraft:campfire')
    assert w.click(use_item)['ret']
    w.drain()
    assert w.block == b.GRILL_LIT and w.above == 'minecraft:air' and w.hand['count'] == 1


check_stove()
print('OK stove placement, event order, survival/creative, rotation, failures, FD heat changes')


def check_grill_feedback(block):
    w.reset_stove()
    w.above = block
    args = dict(blockName=block, dimension=2, posX=1, posY=21, posZ=-2)
    s.on_place(args)
    s.on_tick(args)
    assert not w.events
    state = b.GrillState(w.data)
    for i in (0, 1):
        entry = state.entry(i)
        entry.stack = b.ItemStack(item('barbequesdelight:raw_beef_skewer'))
        entry.duration = 320
        entry.time = i * 140
        entry.display = 'display-%d' % i
    state.save()
    ticks = []
    for tick in range(1, 42):
        before = len(w.events)
        s.on_tick(args)
        if len(w.events) != before:
            ticks.append(tick)
    assert ticks == [1, 21, 41], ticks
    assert b.GrillState(w.data).entry(0).time == 41
    smoke = [v for event, v in w.events if event == 'PlayBarbequesDelightGrillParticle']
    assert len(smoke) == 3
    assert all(len(message['smoke_slots']) == 2 for message in smoke)
    assert smoke[0]['smoke_slots'][0][:3] != smoke[0]['smoke_slots'][1][:3]
    assert [slot[3] for slot in smoke[0]['smoke_slots']] == [False, False]
    assert [slot[3] for slot in smoke[1]['smoke_slots']] == [False, True]

    # 模拟网络传输，再走客户端实际注册的监听器。
    viewer = c.BarbequesDelightClientSystem('bd', 'c')
    for dim in (2, 1):
        w.dim = dim
        w.sounds, w.particles = [], []
        for event, payload in json.loads(json.dumps(w.events)):
            viewer.listeners[c.MOD_NAMESPACE, c.SERVER_SYSTEM_NAME, event][1](payload)
        if dim == 2:
            assert w.sounds == [('ambient.skillet.sizzle', (1.5, 22.0, -1.5))] * 3, w.sounds
            assert len(w.particles) == 3 + 8 + 8  # 架面 + 两个普通槽；第二槽转为浓烟后多 5 缕。
            assert all(name == 'barbequesdelight:grill_steam' and pos[1] >= 22.0
                       for name, pos in w.particles)
            viewer.on_grill_particle(dict(smoke[0], pos=(1000, 22, 1000)))
            assert len(w.particles) == 19
        else:
            assert not w.sounds and not w.particles
    viewer.Destroy()
    w.dim = 2
    w.events = []
    if block == b.GRILL:
        w.block = 'arris:stove_extinguish'
        for _ in range(21):
            s.on_tick(args)
        assert not w.events
        w.block = 'arris:stove'
        s.on_tick(args)
        assert w.events
    state = b.GrillState(w.data)
    for i in (0, 1):
        state.entry(i).stack = b.ItemStack()
    state.save()
    w.events = []
    for _ in range(21):
        s.on_tick(args)
    assert not w.events


for grill_block in (b.GRILL, b.GRILL_LIT):
    check_grill_feedback(grill_block)
for code, names in (('-4', ['ambient.skillet.sizzle', 'block.campfire.crackle']),
                    ('-6', ['ambient.skillet.sizzle'])):
    w.audio_result, w.sounds = code, []
    c.PlayBarbequesDelightSound(dict(soundName='ambient.skillet.sizzle', dimensionId=2, pos=p))
    assert [name for name, pos in w.sounds] == names
del w.audio_result
print('OK grill smoke and sizzle at frozen daytime, two slots, heat loss, empty grill, dimension')


def load(n,wear,raw=False):
    w.__init__()
    name='barbequesdelight:'+('raw' if raw else 'grilled')+'_beef_skewer'
    w.data['cuttingDict']=ItemData.stored(item(name,n,userData={'old':{'data':3}},enchantData=[(1,2)],extraId='foo'))
    w.hand=item('barbequesdelight:pepper_powder',durability=wear)
    return deepcopy(w.data)
def use():
    s.on_block_use(dict(playerId='x',blockName='arris:cutting_board',dimensionId=2,x=1,y=21,z=-2))


def check_board_events():
    for sequence in ('item', 'item block', 'block item', 'item item'):
        before = load(4, 6)
        w.hand = engine_item(w.hand)
        for event in sequence.split():
            if event == 'block':
                use()
            else:
                args = w.click('ServerItemUseOnEvent', blockName='arris:cutting_board', y=21,
                               clickX=0.25, clickY=0.125, clickZ=0.75)
                assert args['ret']
        assert w.data == before and w.hand['durability'] == 6
        w.drain()
        assert b.ItemStack(w.data['cuttingDict']).seasoning() == 'PEPPER'
        assert w.hand['durability'] == 2
        particles = [data for name, data in w.events if 'Particle' in name]
        assert len(particles) == 1
        if sequence.startswith('item'):
            assert particles[0]['pos'] == (1.25, 21.125, -1.25)
    before = load(4, 6)
    w.click('ServerItemUseOnEvent', blockName='arris:cutting_board', y=21,
            itemDict=item('barbequesdelight:cumin_powder'))
    w.drain()
    assert w.data == before and w.hand['durability'] == 6 and not w.events


check_board_events()
print('OK board seasoning with item event alone, both event orders and stale hand')

for n,k in [(1,1),(4,6),(64,64)]:
    start=load(n,k)
    use()
    use()
    assert w.hand['durability']==k and w.data==start
    w.drain()
    assert (w.hand is None if k==n else w.hand['durability']==k-n)
    restored=ItemData.restored(w.data['cuttingDict'])
    assert restored['count']==n and restored['newItemName'].endswith('_pepper')
    assert restored['enchantData']==[(1,2)] and restored['extraId']=='foo'
    assert restored['userData']['old']=={'data':3} and b.ItemStack(restored).seasoning()=='PEPPER'
    assert len([entry for entry in w.events if 'Particle' in entry[0]])==1
    assert ItemData.storable(restored)
    prev=deepcopy(w.hand)
    use()
    w.drain()
    assert w.hand==prev
for scenario in ('insufficient','fail','dimension','swaphand','swapboard','carved','other'):
    old=load(5,4 if scenario=='insufficient' else 6)
    if scenario=='carved':w.carved=True
    if scenario=='other':w.data['cuttingDict']=item('arris:tomato')
    use()
    if scenario=='dimension':w.dim=1
    if scenario=='swaphand':w.hand=item('barbequesdelight:cumin_powder',durability=4)
    if scenario=='swapboard':w.data['cuttingDict']['count']=1
    if scenario=='fail':w.fail=True
    prev=deepcopy((w.hand,w.data))
    try:w.drain()
    except RuntimeError:assert scenario=='fail'
    assert (w.hand,w.data)==prev and not w.events,scenario
load(5,2,raw=True)
w.creative=True
use()
w.drain()
assert w.hand['durability']==2
stack=b.ItemStack(ItemData.restored(w.data['cuttingDict']))
assert stack.seasoning()=='PEPPER'
ent=b.GrillEntry({})
ent.stack=stack.clone(1)
ent.duration=4
ent.tick(True)
ent.tick(True)
assert ent.flip()
ent.tick(True)
ent.tick(True)
assert ent.stack.name.endswith('grilled_beef_skewer_pepper')
print('OK board NBT, seasoning durability, stack 1/4/64, duplicate event, rollback, race, creative, raw -> grilled')

for out,recipe in b.COMPOSITE_RECIPES.items():
    w.__init__()
    inputs=list(recipe.fixed_items)+[ent.stack.name]*recipe.skewer_count
    w.ui={i+1:item(name,2) for i,name in enumerate(inputs)}
    args=dict(playerId='x',itemDict=item(out,2),screenContainerType=1)
    s.on_craft_output(args)
    assert args['cancel'] and not any(w.ui.values())
    result=b.ItemStack(w.inv[0])
    assert result.count==2 and len(result.skewer_snapshots())==recipe.skewer_count
    assert result.name==out+'_fast'
    assert w.inv[1]==item('minecraft:stick',recipe.skewer_count*2)
    assert w.inv.get(2)==(item('minecraft:bowl',2) if out.endswith('bibimbap') else None)
    assert len(w.inv)==2+int(out.endswith('bibimbap'))
print('OK 3 composite crafts x2 with data, no extra sticks or bowls')


def check_engine_stacks():
    tomato = engine_item(item('arris:tomato', 3, enchantData=[(1, 1), (2, 1)]))
    stored = b.ItemStack(ItemData.stored(tomato, 2))
    tomato['enchantData'].reverse()
    assert stored.same_item_and_tags(b.ItemStack(tomato))
    for key, value in (('extraId', 'unique'), ('durability', 1), ('customTips', 'named'),
                       ('userData', {b.SEASONING_KEY: 'CUMIN'}), ('canPlaceOn', ['stone']),
                       ('enchantData', [(1, 2)]), ('newAuxValue', 1), ('unknown', 123)):
        assert not stored.same_item_and_tags(b.ItemStack(dict(tomato, **{key: value}))), key

    w.__init__()
    out = 'barbequesdelight:bibimbap'
    inputs = b.COMPOSITE_RECIPES[out].fixed_items + (ent.stack.name,) * 3
    w.ui = {i+1: engine_item(item(name)) for i, name in enumerate(inputs)}
    w.ui[1] = dict(itemName='arris:cooked_rice', auxValue=0, count=1)
    # 站点预览保留变体，农夫乐事返还接口看到基础成品名，两种名称字段一致。
    binding = {'service': s.seasonings}
    preview = b.ImmersiveCraft._product(lambda cells, base: base, lambda cells: cells, binding)
    settle = b.ImmersiveCraft._settlement(lambda station, player, cells, result: result, binding)
    cells = [w.ui[i] for i in sorted(w.ui)]
    made = preview(cells, dict(itemName=out, count=1))
    base = settle(None, 'x', cells, made)
    assert made['newItemName'] == made['itemName'] == out + '_fast'
    assert base['newItemName'] == base['itemName'] == out

    w.inv = {i: engine_item(item('minecraft:stone', 64)) for i in range(3, 36)}
    w.inv[1] = engine_item(item('minecraft:stick', 61))
    w.inv[2] = engine_item(item('minecraft:bowl', 63, extraId='special'))
    before = deepcopy((w.inv, w.ui))
    args = dict(playerId='x', itemDict=engine_item(item(out)), screenContainerType=1)
    s.on_craft_output(args)
    assert args['cancel'] and (w.inv, w.ui) == before
    w.inv[2]['extraId'] = ''
    del args['cancel']
    s.on_craft_output(args)
    assert args['cancel'] and not any(w.ui.values())
    assert w.inv[0]['newItemName'] == w.inv[0]['itemName'] == out + '_fast'
    assert w.inv[1]['count'] == w.inv[2]['count'] == 64

    # 背包没有空格，已有的同味料理、木棍与碗都够叠。比较不应改写原 NBT。
    w.ui = before[1]
    w.inv[1]['count'], w.inv[2]['count'] = 61, 63
    tags = w.inv[0]['userData']
    for key, kind in ((b.SKEWERS_KEY, 9), (b.DATA_VERSION_KEY, 3)):
        tags[key] = {'__type__': kind, '__value__': tags[key]}
    original = deepcopy(tags)
    del args['cancel']
    s.on_craft_output(args)
    assert args['cancel'] and not any(w.ui.values())
    assert w.inv[0]['count'] == 2 and w.inv[0]['userData'] == original
    assert w.inv[1]['count'] == w.inv[2]['count'] == 64
    a = item('minecraft:stick', userData={'foreign': {'__type__': 1, '__value__': 1}})
    other = item('minecraft:stick', userData={'foreign': {'__type__': 3, '__value__': 1}})
    assert not b.PlayerSlotTransaction.same(a, other)


check_engine_stacks()
print('OK full engine stacks, FD item data, one free slot, tagged remainder rejection')
s.on_tick({"blockName": "arris:cooking_pot"})
from barbequesDelightScripts.Seasoning import RAW_SKEWERS
for skewer in RAW_SKEWERS+b.GRILLED_SKEWERS:
    for flavor,profile in b.SEASONING_BY_ITEM.items():
        load(1,8)
        w.hand["newItemName"]=flavor
        w.data['cuttingDict']['newItemName']=skewer
        use()
        w.drain()
        after=ItemData.restored(w.data['cuttingDict'])
        assert b.ItemStack(after).seasoning()==profile.code
        assert after['newItemName'] in items and w.hand['durability']==7
        assert ItemData.storable(after) and after['enchantData']==[(1,2)]
load(3,3)
w.hand['enchantData']=[(17,2)]
oldrand=b.random.randint
b.random.randint=lambda start,end:end
use()
w.drain()
assert w.hand['durability']==3 and b.ItemStack(w.data['cuttingDict']).seasoning()=='PEPPER'
b.random.randint=oldrand
load(1,0)
use()
w.drain()
assert w.hand is None and b.ItemStack(w.data['cuttingDict']).seasoning()=='PEPPER'
load(1,1)
use()
system.Destroy()
w.drain()
assert w.hand and not w.events
print("OK 120 skewers + seasonings, unbreaking, last use, destroy, tick filtering")
assert not system.listeners
print('PASS',sys.version)
