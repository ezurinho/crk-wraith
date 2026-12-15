-- crk_speed.lua — run inside GameGuardian with Cookie Run Kingdom attached.
-- Sets a 2.5x local speed hack. 4x and up desyncs server timers and eats runs.
gg.setRanges(gg.REGION_ANONYMOUS | gg.REGION_C_ALLOC | gg.REGION_C_BSS)
gg.setSpeed(2.5)
gg.toast("CRK speed 2.5x set")
