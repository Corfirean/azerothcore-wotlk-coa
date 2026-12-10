// SDK self-test plugin. Uses a core class (WorldScript), a core singleton (sWorldSessionMgr) and fmt from
// the host, so loading it proves that the host exports what plugins link against.
#include "CoaPluginApi.h"
#include "Log.h"
#include "ScriptMgr.h"
#include "WorldSessionMgr.h"

namespace
{
    class SdkSampleWorld : public WorldScript
    {
    public:
        SdkSampleWorld() : WorldScript("coa_sdk_sample_world", { WORLDHOOK_ON_STARTUP }) { }
        void OnStartup() override
        {
            LOG_INFO("server.plugins", "sdk-sample: world started, {} active sessions", sWorldSessionMgr->GetActiveSessionCount());
        }
    };

    bool Register() { new SdkSampleWorld(); return true; }
    bool Startup() { return true; }
    void Stopping() { }
    bool Drain() { return true; }
    void Finalize() { }
}

COA_PLUGIN_DEFINE("sdk-sample", "1.0.0", Register, Startup, Stopping, Drain, Finalize)
