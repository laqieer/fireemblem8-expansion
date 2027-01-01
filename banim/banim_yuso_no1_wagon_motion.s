@ vim:ft=armv4
	.global banim_yuso_no1_wagon_script
	.global banim_yuso_no1_wagon_oam_r
	.global banim_yuso_no1_wagon_oam_l
	.include "../include/banim_sheet.inc"
	.include "../include/banim_code.inc"
	.include "../include/banim_code_frame.inc"
@ battle animation 0xCA (ported from FE7 yuso_no1)
	.section .data.oam_l
banim_yuso_no1_wagon_oam_l:
banim_yuso_no1_wagon_oam_frame_0_l:
	banim_frame_oam 0x0, 0x9000, 0x0, 0, -24
	banim_frame_oam 0x4000, 0x5000, 0x80, 0, 8
	banim_frame_oam 0x4000, 0x5000, 0xA0, -32, 8
	banim_frame_oam 0x4000, 0x1000, 0xA4, -48, 8
	banim_frame_oam 0x0, 0x9000, 0x4, -32, -32
	banim_frame_oam 0x8000, 0x9000, 0x8, -48, -32
	banim_frame_oam 0x4000, 0x5000, 0x84, -32, 0
	banim_frame_oam 0x4000, 0x1000, 0x88, -48, 0
	banim_frame_end
	.section .data.oam_r
banim_yuso_no1_wagon_oam_r:
banim_yuso_no1_wagon_oam_frame_0_r:
	banim_frame_oam 0x0, 0x8000, 0x0, -32, -24
	banim_frame_oam 0x4000, 0x4000, 0x80, -32, 8
	banim_frame_oam 0x4000, 0x4000, 0xA0, 0, 8
	banim_frame_oam 0x4000, 0x0, 0xA4, 32, 8
	banim_frame_oam 0x0, 0x8000, 0x4, 0, -32
	banim_frame_oam 0x8000, 0x8000, 0x8, 32, -32
	banim_frame_oam 0x4000, 0x4000, 0x84, 0, 0
	banim_frame_oam 0x4000, 0x0, 0x88, 32, 0
	banim_frame_end
	.section .data.script
banim_yuso_no1_wagon_script:
banim_yuso_no1_wagon_mode_attack_close:
	banim_code_dodge_to_back
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_start_dodge
	banim_code_frame 4, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_wait_hp_deplete
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_end_dodge
	banim_code_end_mode
banim_yuso_no1_wagon_mode_attack_close_back:
	banim_code_dodge_to_back
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_start_dodge
	banim_code_frame 4, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_wait_hp_deplete
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_end_dodge
	banim_code_end_mode
banim_yuso_no1_wagon_mode_attack_close_critical:
	banim_code_dodge_to_back
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_start_dodge
	banim_code_frame 4, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_wait_hp_deplete
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_end_dodge
	banim_code_end_mode
banim_yuso_no1_wagon_mode_attack_close_critical_back:
	banim_code_dodge_to_back
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_start_dodge
	banim_code_frame 4, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_wait_hp_deplete
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_end_dodge
	banim_code_end_mode
banim_yuso_no1_wagon_mode_attack_range:
	banim_code_dodge_to_back
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_start_dodge
	banim_code_frame 4, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_wait_hp_deplete
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_end_dodge
	banim_code_end_mode
banim_yuso_no1_wagon_mode_attack_range_critical:
	banim_code_dodge_to_back
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_start_dodge
	banim_code_frame 4, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_wait_hp_deplete
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_end_dodge
	banim_code_end_mode
banim_yuso_no1_wagon_mode_dodge_close:
	banim_code_dodge_to_back
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_start_dodge
	banim_code_frame 4, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_wait_hp_deplete
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_end_dodge
	banim_code_end_mode
banim_yuso_no1_wagon_mode_dodge_range:
	banim_code_dodge_to_back
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_start_dodge
	banim_code_frame 4, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_wait_hp_deplete
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_end_dodge
	banim_code_end_mode
banim_yuso_no1_wagon_mode_stand_close:
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_wait_hp_deplete
	banim_code_end_mode
banim_yuso_no1_wagon_mode_stand:
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_wait_hp_deplete
	banim_code_end_mode
banim_yuso_no1_wagon_mode_stand_range:
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_wait_hp_deplete
	banim_code_end_mode
banim_yuso_no1_wagon_mode_attack_miss:
	banim_code_dodge_to_back
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_start_dodge
	banim_code_frame 4, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_wait_hp_deplete
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_wagon_oam_frame_0_r - banim_yuso_no1_wagon_oam_r
	banim_code_end_dodge
	banim_code_end_mode
	.section .data.modes
	.word banim_yuso_no1_wagon_mode_attack_close - banim_yuso_no1_wagon_script
	.word banim_yuso_no1_wagon_mode_attack_close_back - banim_yuso_no1_wagon_script
	.word banim_yuso_no1_wagon_mode_attack_close_critical - banim_yuso_no1_wagon_script
	.word banim_yuso_no1_wagon_mode_attack_close_critical_back - banim_yuso_no1_wagon_script
	.word banim_yuso_no1_wagon_mode_attack_range - banim_yuso_no1_wagon_script
	.word banim_yuso_no1_wagon_mode_attack_range_critical - banim_yuso_no1_wagon_script
	.word banim_yuso_no1_wagon_mode_dodge_close - banim_yuso_no1_wagon_script
	.word banim_yuso_no1_wagon_mode_dodge_range - banim_yuso_no1_wagon_script
	.word banim_yuso_no1_wagon_mode_stand_close - banim_yuso_no1_wagon_script
	.word banim_yuso_no1_wagon_mode_stand - banim_yuso_no1_wagon_script
	.word banim_yuso_no1_wagon_mode_stand_range - banim_yuso_no1_wagon_script
	.word banim_yuso_no1_wagon_mode_attack_miss - banim_yuso_no1_wagon_script
	.word 0
	.word 0
	.word 0
	.word 0
	.word 0
	.word 0
	.word 0
	.word 0
	.word 0
	.word 0
	.word 0
	.word 0
