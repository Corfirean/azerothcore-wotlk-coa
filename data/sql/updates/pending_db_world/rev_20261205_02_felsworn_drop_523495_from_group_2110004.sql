-- Spell 523495 does not belong to spell group 2110004. rev_20261127_05_felsworn_extra_spells.sql, already applied by
-- released servers, adds it; its checksum must not change, so the removal is its own migration. Safe to run again.
DELETE FROM `spell_group` WHERE `id` = 2110004 AND `spell_id` = 523495;
