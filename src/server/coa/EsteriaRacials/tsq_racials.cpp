#include "Player.h"
#include "ScriptMgr.h"
#include "SpellAuraEffects.h"
#include "SpellInfo.h"
#include "SpellScript.h"

enum TsqRacials
{
    SPELL_CHILD_OF_THE_TIDES    = 15001261,
    SPELL_BRISTLING_RETALIATION = 15001084,
    SPELL_RETALIATION           = 20230,
    RETALIATION_MS              = 3000,
};

class spell_quillboar_retaliation : public SpellScript
{
    PrepareSpellScript(spell_quillboar_retaliation);

    void HandleDummy(SpellEffIndex)
    {
        Unit* caster = GetCaster();
        if (!caster)
            return;
        caster->CastSpell(caster, SPELL_RETALIATION, true);
        if (Aura* aura = caster->GetAura(SPELL_RETALIATION, caster->GetGUID()))
        {
            aura->SetMaxDuration(RETALIATION_MS);
            aura->SetDuration(RETALIATION_MS);
        }
    }

    void Register() override
    {
        OnEffectHitTarget += SpellEffectFn(spell_quillboar_retaliation::HandleDummy, EFFECT_0, SPELL_EFFECT_DUMMY);
    }
};

class tsq_tortollan_tides : public PlayerScript
{
public:
    tsq_tortollan_tides() : PlayerScript("tsq_tortollan_tides", { PLAYERHOOK_ON_PLAYER_ENTER_COMBAT, PLAYERHOOK_ON_PLAYER_LEAVE_COMBAT }) { }

    static void Set(Player* player, bool combat)
    {
        if (AuraEffect* swim = player->GetAuraEffect(SPELL_CHILD_OF_THE_TIDES, EFFECT_1))
            swim->ChangeAmount(combat ? 0 : swim->GetSpellInfo()->Effects[EFFECT_1].CalcValue(player));
    }

    void OnPlayerEnterCombat(Player* player, Unit*) override { Set(player, true); }
    void OnPlayerLeaveCombat(Player* player) override { Set(player, false); }
};

void AddSC_tsq_racials()
{
    RegisterSpellScript(spell_quillboar_retaliation);
    new tsq_tortollan_tides();
}
