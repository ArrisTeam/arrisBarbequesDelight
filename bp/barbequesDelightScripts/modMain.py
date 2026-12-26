# -*- coding: utf-8 -*-
print("[BD_ITEM_TEST] modMain begin")

from mod.common.mod import Mod
from .Config import MOD_NAMESPACE, SERVER_SYSTEM_NAME, CLIENT_SYSTEM_NAME


@Mod.Binding(name=MOD_NAMESPACE, version="1.0.2")
class BarbequesDelightMod(object):
    """由网易入口分别注册双端系统，避免提前导入另一端的业务模块。"""

    @Mod.InitServer()
    def serverInit(self):
        import mod.server.extraServerApi as serverApi
        serverApi.RegisterSystem(
            MOD_NAMESPACE, SERVER_SYSTEM_NAME,
            "barbequesDelightScripts.Server.BarbequesDelightServerSystem"
        )
        print("[BD_ITEM_TEST] native server lifecycle entered")

    @Mod.InitClient()
    def clientInit(self):
        import mod.client.extraClientApi as clientApi
        clientApi.RegisterSystem(
            MOD_NAMESPACE, CLIENT_SYSTEM_NAME,
            "barbequesDelightScripts.Client.BarbequesDelightClientSystem"
        )
        print("[BD_ITEM_TEST] native client lifecycle entered")


print("[BD_ITEM_TEST] native modMain ready")
