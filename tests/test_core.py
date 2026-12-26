# -*- coding: utf-8 -*-
"""模拟网易引擎，核对事件注册、热源、砧板调味、烤制与常规合成。"""
from __future__ import print_function
from copy import deepcopy
from types import ModuleType
import sys, json, glob, os
import bdtest

bdtest.setup()
from arrisFarmersDelightScripts.Api.ExtensionApi import getExtensionApi, Devices, Events
from arrisFarmersDelightScripts.Shared.Rules.HandsOn import ItemData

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

w=World()
mock('mod')
for side in ('server','client'):
    mock('mod.'+side)
    api=mock('mod.'+side+'.extra'+side.capitalize()+'Api')
    api.GetServerSystemCls=api.GetClientSystemCls=lambda:Native
    api.GetEngineCompFactory=api.GetSystem=api.GetMinecraftEnum=lambda *a:w
    api.GetEngineNamespace=lambda:'Minecraft'
    api.GetEngineSystemName=lambda:'Engine'
    api.GetLevelId=lambda:1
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
def load(n,wear,raw=False):
    w.__init__()
    name='barbequesdelight:'+('raw' if raw else 'grilled')+'_beef_skewer'
    w.data['cuttingDict']=ItemData.stored(item(name,n,userData={'old':{'data':3}},enchantData=[(1,2)],extraId='foo'))
    w.hand=item('barbequesdelight:pepper_powder',durability=wear)
    return deepcopy(w.data)
def use():
    s.on_block_use(dict(playerId='x',blockName='arris:cutting_board',dimensionId=2,x=1,y=21,z=-2))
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
