-- Classic classes: starting spells the client DBC promises but nobody granted, and their empty default action bars.
--
-- The CoA client DBC replaced several stock skill lines of the classic classes (163 Marksmanship, 237, 253, 256, 257, ...)
-- with Ascension lines (11163, ...). The stock `playercreateinfo_skills` rows still name the old lines, so the worldserver
-- logs "Wrong skill id 163 in `playercreateinfo_skills` table, ignoring." at every start and a fresh Hunter never learned
-- Auto Shot (spell 75). The same gap hid three more level 1 abilities: Shaman Primal Strike, Warrior Defiance Expertise
-- passive and Paladin Judgement Anti-Parry/Dodge passive.
--
-- Separately, the default action bars (`playercreateinfo_action`) were filled before the classic spells (Bronzebeard copies,
-- id + 1100000) were learned at the first login, so Player::IsActionButtonDataValid dropped every spell button. The spells
-- of the default bars are now learned at character creation and the bars name the ids the characters actually know.
--
-- Safe to run again: inserts are IGNORE, the bar update only matches the old stock ids, the arrow update only matches 1.

-- 1. Spells learned at character creation (every race, including the custom ones).
--    Class masks: Warrior 1, Paladin 2, Hunter 4, Rogue 8, Priest 16, Shaman 64, Mage 128, Warlock 256, Druid 1024.
INSERT IGNORE INTO `playercreateinfo_spell_custom` (`racemask`, `classmask`, `Spell`, `Note`) VALUES
 (0,    4,    75, 'classic Hunter: Auto Shot (the DBC puts it on skill 11163, which nothing grants)'),
 (0,   64, 1117365, 'classic Shaman: Primal Strike (Enhancement line 11373 is not granted)'),
 (0,    1, 1145471, 'classic Warrior: Defiance Expertise passive (Protection line 11257 is not granted)'),
 (0,    2, 1160091, 'classic Paladin: Judgement Anti-Parry/Dodge passive (Retribution line 11184 is not granted)'),
 -- spells on the default action bars, learned now so that the buttons survive character creation
 (0,    1, 1100078, 'classic start bar: Heroic Strike'),
 (0,    2, 1100635, 'classic start bar: Holy Light'),
 (0,    2, 1121084, 'classic start bar: Seal of Righteousness'),
 (0,    4, 1102973, 'classic start bar: Raptor Strike'),
 (0,    8, 1101752, 'classic start bar: Sinister Strike'),
 (0,    8, 1102098, 'classic start bar: Eviscerate'),
 (0,   16, 1100585, 'classic start bar: Smite'),
 (0,   16,    2050, 'classic start bar: first heal'),
 (0,   64, 1100331, 'classic start bar: Healing Wave'),
 (0,   64, 1100403, 'classic start bar: Lightning Bolt'),
 (0,  128, 1100133, 'classic start bar: Fireball'),
 (0,  128, 1100168, 'classic start bar: Frost Armor'),
 (0,  256, 1100686, 'classic start bar: Shadow Bolt'),
 (0,  256, 1100687, 'classic start bar: Demon Skin'),
 (0, 1024, 1105176, 'classic start bar: Wrath'),
 (0, 1024, 1105185, 'classic start bar: Healing Touch');

-- 2. The book trainer offers the same spells for free, so existing characters can also learn them from a class trainer.
INSERT IGNORE INTO `trainer_spell`
 (`TrainerId`, `SpellId`, `MoneyCost`, `ReqSkillLine`, `ReqSkillRank`, `ReqAbility1`, `ReqAbility2`, `ReqAbility3`, `ReqLevel`) VALUES
 (900100,      75,     0, 0, 0, 0, 0, 0, 1),
 (900100, 1117365,     0, 0, 0, 0, 0, 0, 1),
 (900100, 1145471,     0, 0, 0, 0, 0, 0, 1),
 (900100, 1160091,     0, 0, 0, 0, 0, 0, 1);

-- 3. Default action bars name the copies the classic classes learn (the client stores copies when a spell is dragged out of
--    the spellbook). Racial buttons and Auto Attack are not touched.
UPDATE `playercreateinfo_action` SET `action` = `action` + 1100000
WHERE `type` = 0 AND (`class`, `action`) IN
 ((1, 78), (2, 635), (2, 21084), (3, 2973), (4, 1752), (4, 2098), (5, 585), (7, 331), (7, 403),
  (8, 133), (8, 168), (9, 686), (9, 687), (11, 5176), (11, 5185));

-- 4. Auto Shot needs ammunition: the Gnome Hunter kit carried a single arrow (every other race gets 200).
UPDATE `playercreateinfo_item` SET `amount` = 200 WHERE `race` = 7 AND `class` = 3 AND `itemid` = 2512 AND `amount` = 1;
