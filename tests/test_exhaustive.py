# -*- coding: utf-8 -*-
"""穷举三种组合料理的调味排列，比较两条合成路径的食用效果。"""
from __future__ import print_function
import itertools
import test_grid as t
from barbequesDelightScripts import Server, Seasoning
def check_eat(item,flavors):
    actions=[]
    effects=[]
    food=Server.SeasonedFoodService()
    food._apply_finish_actions=lambda p,a:actions.extend(a)
    food._apply_effects=lambda p,e:effects.extend(e)
    args={'playerId':'p','itemDict':item}
    food.on_eat(args)
    expected=[{'CHILI':'fire','CUMIN':'heal','BUFFALO':'fire'}[code] for code in flavors if code in ('CHILI','CUMIN','BUFFALO')]
    assert actions==expected,(actions,expected)
    assert (args['hunger'],args['nutrition'])==Seasoning.FOOD_VALUES[Seasoning.SeasoningLogic.canonical_item(item['newItemName'])]
    assert [s.seasoning for s in Server.ItemStack(item).skewer_snapshots()]==list(flavors)
    return [(e.name,e.amplifier,e.chance,e.duration) for e in effects]
t.service.attach_crafting()
assert t.service.detach_crafting
cases=0
for out in t.names:
    for flavors in itertools.product([None,'CHILI','PEPPER','CUMIN','BUFFALO','BARBEQUE','HONEY_MUSTARD'],repeat=Seasoning.COMPOSITE_RECIPES[out].skewer_count):
        qty=3 if cases%2 else 1
        result=t.run(out,flavors,qty)
        expected=out+('_fast' if 'PEPPER' in flavors else '')+('_always' if 'CHILI' in flavors else '')
        assert result['newItemName']==expected,(result,expected)
        normal=t.normal(out,t.stacks(out,flavors,1)).raw
        assert check_eat(result,flavors)==check_eat(normal,flavors)
        cases+=1
assert cases == 399, cases
print('PASS %d combinations of 0-3 seasoned skewers, NBT, use flags, effects and actions'%cases)
t.service.detach_crafting()
