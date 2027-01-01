@ vim:ft=armv4
	.global banim_yuso_no1_tent_script
	.global banim_yuso_no1_tent_oam_r
	.global banim_yuso_no1_tent_oam_l
	.include "../include/banim_sheet.inc"
	.include "../include/banim_code.inc"
	.include "../include/banim_code_frame.inc"
@ battle animation 0xC9 (ported from FE7 yuso_no1)
	.section .data.oam_l
banim_yuso_no1_tent_oam_l:
banim_yuso_no1_tent_oam_frame_0_l:
	banim_frame_oam 0x4000, 0x9000, 0xC0, -5, 4
	banim_frame_oam 0x4000, 0x9000, 0xC4, -37, 4
	banim_frame_oam 0x0, 0x9000, 0xA, -5, -28
	banim_frame_oam 0x8000, 0x9000, 0xE, -21, -28
	banim_frame_oam 0x8000, 0x5000, 0x10, -29, -28
	banim_frame_oam 0x4000, 0x1000, 0xA6, -13, -36
	banim_frame_end
	.section .data.oam_r
banim_yuso_no1_tent_oam_r:
banim_yuso_no1_tent_oam_frame_0_r:
	banim_frame_oam 0x4000, 0x8000, 0xC0, -27, 4
	banim_frame_oam 0x4000, 0x8000, 0xC4, 5, 4
	banim_frame_oam 0x0, 0x8000, 0xA, -27, -28
	banim_frame_oam 0x8000, 0x8000, 0xE, 5, -28
	banim_frame_oam 0x8000, 0x4000, 0x10, 21, -28
	banim_frame_oam 0x4000, 0x0, 0xA6, -3, -36
	banim_frame_end
	.section .data.script
banim_yuso_no1_tent_script:
banim_yuso_no1_tent_mode_attack_close:
	banim_code_dodge_to_back
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_start_dodge
	banim_code_frame 4, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_wait_hp_deplete
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_end_dodge
	banim_code_end_mode
banim_yuso_no1_tent_mode_attack_close_back:
	banim_code_dodge_to_back
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_start_dodge
	banim_code_frame 4, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_wait_hp_deplete
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_end_dodge
	banim_code_end_mode
banim_yuso_no1_tent_mode_attack_close_critical:
	banim_code_dodge_to_back
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_start_dodge
	banim_code_frame 4, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_wait_hp_deplete
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_end_dodge
	banim_code_end_mode
banim_yuso_no1_tent_mode_attack_close_critical_back:
	banim_code_dodge_to_back
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_start_dodge
	banim_code_frame 4, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_wait_hp_deplete
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_end_dodge
	banim_code_end_mode
banim_yuso_no1_tent_mode_attack_range:
	banim_code_dodge_to_back
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_start_dodge
	banim_code_frame 4, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_wait_hp_deplete
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_end_dodge
	banim_code_end_mode
banim_yuso_no1_tent_mode_attack_range_critical:
	banim_code_dodge_to_back
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_start_dodge
	banim_code_frame 4, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_wait_hp_deplete
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_end_dodge
	banim_code_end_mode
banim_yuso_no1_tent_mode_dodge_close:
	banim_code_dodge_to_back
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_start_dodge
	banim_code_frame 4, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_wait_hp_deplete
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_end_dodge
	banim_code_end_mode
banim_yuso_no1_tent_mode_dodge_range:
	banim_code_dodge_to_back
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_start_dodge
	banim_code_frame 4, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_wait_hp_deplete
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_end_dodge
	banim_code_end_mode
banim_yuso_no1_tent_mode_stand_close:
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_wait_hp_deplete
	banim_code_end_mode
banim_yuso_no1_tent_mode_stand:
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_wait_hp_deplete
	banim_code_end_mode
banim_yuso_no1_tent_mode_stand_range:
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_wait_hp_deplete
	banim_code_end_mode
banim_yuso_no1_tent_mode_attack_miss:
	banim_code_dodge_to_back
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_start_dodge
	banim_code_frame 4, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_wait_hp_deplete
	banim_code_frame 1, banim_yuso_no1_sheet_0, 0, banim_yuso_no1_tent_oam_frame_0_r - banim_yuso_no1_tent_oam_r
	banim_code_end_dodge
	banim_code_end_mode
	.section .data.modes
	.word banim_yuso_no1_tent_mode_attack_close - banim_yuso_no1_tent_script
	.word banim_yuso_no1_tent_mode_attack_close_back - banim_yuso_no1_tent_script
	.word banim_yuso_no1_tent_mode_attack_close_critical - banim_yuso_no1_tent_script
	.word banim_yuso_no1_tent_mode_attack_close_critical_back - banim_yuso_no1_tent_script
	.word banim_yuso_no1_tent_mode_attack_range - banim_yuso_no1_tent_script
	.word banim_yuso_no1_tent_mode_attack_range_critical - banim_yuso_no1_tent_script
	.word banim_yuso_no1_tent_mode_dodge_close - banim_yuso_no1_tent_script
	.word banim_yuso_no1_tent_mode_dodge_range - banim_yuso_no1_tent_script
	.word banim_yuso_no1_tent_mode_stand_close - banim_yuso_no1_tent_script
	.word banim_yuso_no1_tent_mode_stand - banim_yuso_no1_tent_script
	.word banim_yuso_no1_tent_mode_stand_range - banim_yuso_no1_tent_script
	.word banim_yuso_no1_tent_mode_attack_miss - banim_yuso_no1_tent_script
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
