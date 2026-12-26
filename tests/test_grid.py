# -*- coding: utf-8 -*-
"""装入沉浸式前置站点和农夫乐事返还逻辑，检查 3×3 与 2×2 合成。"""
from __future__ import print_function
import sys, os, glob, json, copy, types, importlib
import bdtest

bp = bdtest.setup(immersive=True)
import dgtest,dginv,dgvanilla
import test_diegesis_vanilla_table as bench
from arrisFarmersDelightScripts.Api.ExtensionApi import getExtensionApi
import arrisFarmersDelightScripts.Server.Helpers
import arrisFarmersDelightScripts.Compat.Diegesis
import arrisFarmersDelightScripts.QuModLibs

def stub(name,**attrs):
    m=types.ModuleType(name)
    sys.modules[name]=m
    m.__dict__.update(attrs)
    if '.' in name:
        p,k=name.rsplit('.',1)
        setattr(sys.modules[p], k, m)
    return m

class Factory(object):
    port=None
    def CreateRecipe(self,level):
        return self
    def GetRecipesByInput(self,name,tag,aux,limit):
        return self.port.recipesByInput(name,aux,tag)
factory=Factory()
stub('mod')
stub('mod.server')
api=stub('mod.server.extraServerApi',GetServerSystemCls=lambda:object,GetLevelId=lambda:'level',GetSystem=lambda *a:None,
         GetEngineCompFactory=lambda:factory,ImportModule=importlib.import_module)
stub('arrisFarmersDelightScripts.QuModLibs.Server',serverApi=api)
stub('arrisFarmersDelightScripts.Server.Helpers.Engine',levelId='level',compFactory=factory)
stub('arrisFarmersDelightScripts.Compat.Diegesis.BoardSwitch',boardOn=lambda p:False)
from arrisFarmersDelightScripts.Compat.Diegesis import TableHooksLink as link
from barbequesDelightScripts import Server as bb, Seasoning as cfg
ext=getExtensionApi('server')
service=bb.BarbequesDelightBlockService()
# 调用农夫乐事接口登记返还物，先卸下合成适配来验证基线。
service.on_farmers_delight_ready({'extension':ext})
assert service.detach_crafting
service.detach_crafting()
service.detach_crafting=None
item=dgvanilla.item
census=dgvanilla.census
hooks=bench.TableHooks
crafting=dgtest.load('Vanilla.Shared.Rules.Crafting')
names=cfg.COMPOSITE_FOODS
def load_json(f):
    x=json.loads(open(f,'rb').read().decode('utf-8-sig'))
    if sys.version_info[0]==2:
        def text(v):
            if isinstance(v,unicode):return v.encode('utf-8')
            if isinstance(v,list):return list(map(text,v))
            if isinstance(v,dict):return dict((text(k),text(b)) for k,b in v.items())
            return v
        x=text(x)
    return x
tags={}
for f in glob.glob(os.path.join(bp,'netease_items_beh','*.json')):
    spec=load_json(f)['minecraft:item']
    for tag in spec['components'].get('minecraft:tags',{}).get('tags',[]):
        tags.setdefault(tag,[]).append(spec['description']['identifier'])
assert len(tags['barbequesdelight:grilled_skewers'])==30
recipes={}
for f in glob.glob(os.path.join(bp,'recipes','*.json')):
    r=load_json(f).get('minecraft:recipe_shapeless')
    if not r or r['result']['item'] not in names:continue
    ings=[dict(item=tags[e['tag']] if 'tag' in e else e['item'],data=0) for e in r['ingredients']]
    record={'ingredients':ings,'result':[dict(r['result'],data=0)]}
    for ent in ings:
        for v in ent['item'] if isinstance(ent['item'],list) else [ent['item']]:
            if record not in recipes.setdefault(('crafting_table',v,0),[]):
                recipes[('crafting_table',v,0)].append(record)
def create(inv=False,spot=bench.NORTH_SPOT):
    w,m,p,s=dginv.server() if inv else bench._table(spot)
    factory.port=p
    p.recipes.update(copy.deepcopy(recipes))
    link._kinds.clear()
    assert link.addReturns()
    return w,m,p,s
def stacks(out,flavors,amount):
    recipe=cfg.COMPOSITE_RECIPES[out]
    result=[item(v,amount) for v in recipe.fixed_items]
    for i,code in enumerate(flavors):
        name=cfg.GRILLED_SKEWERS[4+i]
        if code in ('PEPPER','CHILI'):
            result.append(item(name+'_'+code.lower(),amount))
        elif code:
            result.append(item(name,amount,userData={cfg.SEASONING_KEY:dgvanilla.wrap(8,code)}))
        else: result.append(item(name,amount))
    return result
def fill(m,s,out,flavors,amount,inv=False):
    stacks0=stacks(out,flavors,amount)
    if inv:
        for i,v in enumerate(stacks0):assert dginv.put(m,'craft',i,v)
    else:
        idx=crafting.toWorld(list(range(9)),crafting.sideOfYaw(s.yaw))
        for i,v in enumerate(stacks0):assert bench._put(m,idx.index(i),v)
    return stacks0

def check_product(prod,ref,qty):
    assert prod and prod['newItemName']==ref.name and prod['count']==qty,(prod,ref.raw,qty)
    actual=bb.ItemStack(prod)
    assert cfg.serialize_snapshots(actual.skewer_snapshots())==cfg.serialize_snapshots(ref.skewer_snapshots()),(prod,ref.raw)
    assert actual.data_version()==cfg.DATA_VERSION
    assert prod.get('customTips')==ref.raw.get('customTips'), (prod,ref.raw)
def normal(out,inputs):
    ref=bb.ItemStack(item(out))
    ref.set_skewer_snapshots(cfg.COMPOSITE_RECIPES[out].match(inputs))
    service.seasonings.decorate('p',ref)
    return ref
def run(out,flavors,amount=1,inv=False,spot=bench.NORTH_SPOT,adapt=True):
    w,m,p,s=create(inv,spot)
    inputs=fill(m,s,out,flavors,amount,inv)
    ref=normal(out,inputs)
    pre=s.state.getData()['result']
    assert not w.errors,w.errors
    if adapt:check_product(pre,ref,1)
    else: assert pre['newItemName']==out and not pre.get('userData'),pre
    assert (dginv.craft if inv else bench._craft)(m,s,amount>1),w.errors
    assert not w.errors,w.errors
    assert dgvanilla.effects(w,'crafted')[-1]['count']==amount
    assert census(m,'minecraft:stick')==len(flavors)*amount,('stick',census(m,'minecraft:stick'),out,flavors)
    assert census(m,'minecraft:bowl')==int(out==names[2])*amount,('bowl',out)
    assert not any(census(m,v['newItemName']) for v in inputs)
    if adapt:
        if amount==1:check_product(dgvanilla.hand(m),ref,1)
        else:
            done=[v for v in w.players['p']['inv'] if v and v['newItemName']==ref.name]
            assert len(done)==1,done
            check_product(done[0],ref,amount)
    m.close('p','closed')
    assert not w.errors,w.errors
    assert census(m,ref.name if adapt else out)==amount
    assert census(m,'minecraft:stick')==len(flavors)*amount
    assert census(m,'minecraft:bowl')==int(out==names[2])*amount
    return pre
if __name__=='__main__':
    run(names[2],['CHILI','PEPPER','CUMIN'],adapt=False)
    run(names[0],['CHILI'],inv=True,adapt=False)
    print('PASS real 3x3 + 2x2 baseline and FD hook')
def check_conflicts(inv):
    for tag in ('different','same','full','veto','stale'):
        w,m,p,s=create(inv)
        inputs=fill(m,s,names[0],['CUMIN'],1,inv)
        before=copy.deepcopy(s.state.getItems('craft' if inv else 'grid'))
        ref=normal(names[0],inputs)
        check_product(s.state.getData()['result'],ref,1)
        act=dginv.act if inv else dgvanilla.act
        if tag in ('different','same'):
            other=normal(names[0],stacks(names[0],['BARBEQUE' if tag=='different' else 'CUMIN'],1))
            assert other.name==ref.name
            w.players['p']['inv'][1]=copy.deepcopy(other.raw)
            assert act(m,dgvanilla.invClick(1))
        if tag=='full':w.players['p']['inv']=[item('minecraft:dirt',64) for _ in range(36)]
        if tag=='veto':
            hooks.addVeto(lambda p,prod,cells:'denied')
        if tag=='stale':
            assert act(m,dgvanilla.custom('craft',{'kind':'stale','shift':False}))
        else:
            assert (dginv.craft if inv else bench._craft)(m,s,tag=='full')
        if tag=='same':
            check_product(dgvanilla.hand(m),ref,2)
            assert census(m,'minecraft:stick')==1
        else:
            assert dgvanilla.effects(w,'denied')[-1]['reason']==dict(different='hands_full',full='full',veto='veto',stale='changed')[tag]
            assert s.state.getItems('craft' if inv else 'grid')==before
            assert census(m,'minecraft:stick')==0
            if tag=='different': check_product(dgvanilla.hand(m),other,1)
        assert not w.errors,w.errors
        m.close('p','closed')
    print('PASS same/different NBT, no room, veto, stale', '2x2' if inv else '3x3')

def check_reuse(inv):
    w,m,p,s=create(inv)
    inputs=fill(m,s,names[0],['BARBEQUE'],2,inv)
    ref=normal(names[0],inputs)
    craft=dginv.craft if inv else bench._craft
    act=dginv.act if inv else dgvanilla.act
    assert craft(m,s,False)
    check_product(s.state.getData()['result'],ref,1)
    check_product(dgvanilla.hand(m),ref,1)
    assert act(m,dgvanilla.invClick(12))
    assert craft(m,s,True)
    check_product(w.players['p']['inv'][12],ref,2)
    assert census(m,'minecraft:stick')==2
    assert not w.errors,w.errors
    m.close('p','closed')
    print('PASS click then Shift', '2x2' if inv else '3x3')

def check_simple(inv):
    w,m,p,s=create(inv)
    if inv:assert dginv.put(m,'craft',0,item(dginv.LOG,2))
    else:assert bench._put(m,0,item(dginv.LOG,2))
    assert s.state.getData()['result']['newItemName']==dginv.PLANKS
    assert (dginv.craft if inv else bench._craft)(m,s,True)
    assert census(m,dginv.PLANKS)==8 and not census(m,'minecraft:stick')
    assert not w.errors,w.errors
    m.close('p','closed')

if __name__=='__main__' and '--baseline' not in sys.argv:
    from barbequesDelightScripts import ImmersiveCraft as adapter
    from arrisDiegesisScripts.Vanilla.Server import GridCraft, InventoryLogic, TableLogic
    def originals():
        return tuple(cls.__dict__[k] for cls,k in ((GridCraft.GridCraft,'_step'),(InventoryLogic.InventoryLogic,'product'),(TableLogic.TableLogic,'product')))
    base=originals()
    uninstall=adapter.install(api,service.seasonings)
    assert callable(uninstall),uninstall
    for inv in (False,True):
        cases=0
        for out in names[:1] if inv else names:
            count=cfg.COMPOSITE_RECIPES[out].skewer_count
            for n in [1,3]:
                for flav in [None,'CHILI','PEPPER','CUMIN','BUFFALO','BARBEQUE','HONEY_MUSTARD']:
                    run(out,[flav]*count,n,inv)
                    cases+=1
                if count>1:
                    for side in (bench.NORTH_SPOT,bench.EAST_SPOT,bench.SOUTH_SPOT,(bench.POS[0]-1.5,bench.POS[1],bench.POS[2]+0.5)):
                        run(out,['CHILI','PEPPER','CUMIN'][:count],n,inv,side)
                        cases+=1
        print('PASS %d real Manager scenarios'%cases,'2x2' if inv else '3x3')
        check_conflicts(inv)
        check_reuse(inv)
        check_simple(inv)
    uninstall()
    assert originals()==base
    run(names[2],['CHILI','PEPPER','CUMIN'],adapt=False)
    run(names[0],['CHILI'],inv=True,adapt=False)
    uninstall=adapter.install(api,service.seasonings)
    run(names[2],['CHILI','PEPPER','CUMIN'],3)
    uninstall()
    assert originals()==base
    print('PASS uninstall, reinstall and return to baseline')

def check_two_players():
    w,m,p,s=create()
    w.addPlayer('q',bench.EAST_SPOT)
    assert m.open('q',list(bench.POS))
    dgvanilla.ticks(m,0.1)
    t=m.sessions['q'].station
    assert t is not s
    food=names[2]
    def mixed(station,player,flavors,n):
        inputs=stacks(food,flavors,n)
        idx=crafting.toWorld(list(range(9)),crafting.sideOfYaw(station.yaw))
        for i,v in enumerate(inputs):assert bench._put(m,idx.index(i),v,playerId=player)
        return normal(food,inputs)
    a=mixed(s,'p',['CUMIN','PEPPER','CHILI'],2)
    b=mixed(t,'q',['CHILI','PEPPER','BARBEQUE'],1)
    assert a.name==b.name and a.raw['userData']!=b.raw['userData']
    check_product(t.state.getData()['result'],b,1)
    check_product(s.state.getData()['result'],a,1)
    assert bench._craft(m,t,False,'q')
    check_product(dgvanilla.hand(m,'q'),b,1)
    assert bench._craft(m,s,True,'p')
    made=[v for v in w.players['p']['inv'] if v and v['newItemName']==a.name]
    assert len(made)==1
    check_product(made[0],a,2)
    check_product(dgvanilla.hand(m,'q'),b,1)
    m.close('q','closed')
    m.close('p','closed')
    assert census(m,'minecraft:stick')==9 and census(m,'minecraft:bowl')==3 and census(m,a.name)==3
    assert not w.errors,w.errors
    print('PASS two players on one workstation, distinct seasonings and orientations')
def check_nbt_change(inv):
    w,m,p,s=create(inv)
    old=fill(m,s,names[0],['CUMIN'],1,inv)
    check_product(s.state.getData()['result'],normal(names[0],old),1)
    token=s.state.getData()['kind']
    new=stacks(names[0],['BUFFALO'],1)
    act=dginv.act if inv else dgvanilla.act
    group='craft' if inv else 'grid'
    idx=2 if inv else crafting.toWorld(list(range(9)),crafting.sideOfYaw(s.yaw)).index(2)
    assert act(m,dgvanilla.click(group,index=idx))
    assert act(m,dgvanilla.invClick(1))
    if inv: assert dginv.put(m,'craft',idx,new[2])
    else: assert bench._put(m,idx,new[2])
    assert s.state.getData()['kind']!=token
    check_product(s.state.getData()['result'],normal(names[0],new),1)
    assert act(m,dgvanilla.custom('craft',{'kind':token,'shift':False}))
    assert dgvanilla.effects(w,'denied')[-1]['reason']=='changed'
    assert not census(m,'minecraft:stick')
    assert (dginv.craft if inv else bench._craft)(m,s)
    check_product(dgvanilla.hand(m),normal(names[0],new),1)
    m.close('p','closed')
    assert census(m,'minecraft:stick')==1 and not w.errors
    print('PASS same input ID/count changed seasoning on same grid', '2x2' if inv else '3x3')
if __name__=='__main__' and '--baseline' not in sys.argv:
    service.attach_crafting()
    uninstall=service.detach_crafting
    for _ in range(2):
        assert adapter.install(api,service.seasonings) is uninstall
    check_two_players()
    check_nbt_change(False)
    check_nbt_change(True)
    new=adapter.install(api,bb.SeasoningService())
    uninstall()
    assert callable(new) and originals()!=base
    run(names[1],['PEPPER','CHILI'],3)
    new()
    assert originals()==base
    print('PASS duplicate attach and hot reload')
