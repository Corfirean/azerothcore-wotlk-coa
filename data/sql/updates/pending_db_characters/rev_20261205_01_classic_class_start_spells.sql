-- Characters created before the fix never learned these level 1 abilities of the classic classes (see the world update
-- rev_20261205_01_classic_class_start_spells.sql). Give them to the existing characters. Safe to run again.
INSERT IGNORE INTO `character_spell` (`guid`, `spell`, `specMask`) SELECT `guid`, 75, 255 FROM `characters` WHERE `class` = 3;
INSERT IGNORE INTO `character_spell` (`guid`, `spell`, `specMask`) SELECT `guid`, 1117365, 255 FROM `characters` WHERE `class` = 7;
INSERT IGNORE INTO `character_spell` (`guid`, `spell`, `specMask`) SELECT `guid`, 1145471, 255 FROM `characters` WHERE `class` = 1;
INSERT IGNORE INTO `character_spell` (`guid`, `spell`, `specMask`) SELECT `guid`, 1160091, 255 FROM `characters` WHERE `class` = 2;
