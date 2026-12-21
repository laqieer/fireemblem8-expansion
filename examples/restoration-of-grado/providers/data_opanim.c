#include "global.h"
#include "proc.h"
#include "opanim.h"

/* Restoration of Grado Opening Animation Proc script provider.
 * Replaces stock src/data/opanim.c in Grado non-reference profiles so the
 * opening flows cleanly from the Magvel World Map + fog prelude directly into
 * GatherUnits -> Grado's 12-segment Face Montage -> Grado Title Screen,
 * omitting all eight vanilla hero full-screen anime cut-ins (Ephraim, Eirika,
 * Joshua, L'Arachel, Seth, Myrrh, Saleh, Tethys). */

void GradoOpAnim_PrepareMontagePrelude(struct ProcOpAnim * proc);
void GradoOpAnim_FadeOutBgm(struct ProcOpAnim * proc);
void OpAnimApplyScrollAndPalettes(struct Proc * proc);
void OpAnimFaceMontageBegin(struct Proc * proc);
void OpAnimFaceMontageEwanGroup(struct Proc * proc);
void OpAnimFaceMontageGarciaGroup(struct Proc * proc);
void OpAnimFaceMontageVanessaGroup(struct Proc * proc);
void OpAnimFaceMontageGilliamGroup(struct Proc * proc);
void OpAnimFaceMontageColmGroup(struct Proc * proc);
void OpAnimFaceMontageKnollGroup(struct Proc * proc);
void OpAnimFaceMontageLuteGroup(struct Proc * proc);
void OpAnimFaceMontageDuesselGroup(struct Proc * proc);
void OpAnimFaceMontageKyleGroup(struct Proc * proc);
void OpAnimFaceMontageValterGroup(struct Proc * proc);
void OpAnimFaceMontageLyonGroup(struct Proc * proc);
void OpAnimFaceMontageBlendOut(struct Proc * proc);
void OpAnimFadeToWhite(struct Proc * proc);
void OpAnimGatherUnitsBegin(struct Proc * proc);
void OpAnimGatherUnitsMain(struct Proc * proc);
void OpAnimGatherUnitsEnd(struct Proc * proc);
void OpAnimSetupWalkingObjWindow(struct Proc * proc);
void OpAnimTitleFlyInSeg1(struct Proc * proc);
void OpAnimTitleFlyInSeg2(struct Proc * proc);
void OpAnimTitleFlyInSeg3(struct Proc * proc);
void OpAnimTitleFlyInSeg4(struct Proc * proc);
void OpAnimTitleFlyInSeg5(struct Proc * proc);
void OpAnimTitleFlyInSeg6(struct Proc * proc);
void OpAnimTitleFlyInSeg7(struct Proc * proc);
void OpAnimTitleFlyInSeg8(struct Proc * proc);
void OpAnimTitleFlyInSeg9(struct Proc * proc);
void OpAnimTitleFlyInSeg10(struct Proc * proc);
void OpAnimTitleFlyInSeg11(struct Proc * proc);
void OpAnimTitleFlyInSeg12(struct Proc * proc);
void OpAnimEnd(struct Proc * proc);

struct ProcCmd CONST_DATA ProcScr_OpAnim[] =
{
    PROC_YIELD,
    PROC_CALL(OpAnimInit),
    PROC_YIELD,
    PROC_CALL(SetupOpAnimWorldMapfx),
    PROC_START_CHILD(ProcScr_OpAnimBLDALPHA),
    PROC_WHILE(OpAnimBldAlphaExists),
    PROC_CALL(OpAnimUpdateScreen1),
    PROC_REPEAT(OpAnimWorldMapfxMain),
    PROC_CALL(OpAnimSetupCharacterScene),
    PROC_YIELD,
    PROC_REPEAT(GradoOpAnim_PrepareMontagePrelude),
    PROC_CALL(OpAnimGatherUnitsBegin),
    PROC_REPEAT(OpAnimGatherUnitsMain),
    PROC_CALL(OpAnimGatherUnitsEnd),
    PROC_CALL(OpAnimApplyScrollAndPalettes),
    PROC_REPEAT(OpAnimFaceMontageBegin),
    PROC_CALL(OpAnimSetupWalkingObjWindow),
    PROC_REPEAT(OpAnimTitleFlyInSeg1),
    PROC_CALL(OpAnimApplyScrollAndPalettes),
    PROC_REPEAT(OpAnimFaceMontageEwanGroup),
    PROC_CALL(OpAnimSetupWalkingObjWindow),
    PROC_REPEAT(OpAnimTitleFlyInSeg2),
    PROC_CALL(OpAnimApplyScrollAndPalettes),
    PROC_REPEAT(OpAnimFaceMontageGarciaGroup),
    PROC_CALL(OpAnimSetupWalkingObjWindow),
    PROC_REPEAT(OpAnimTitleFlyInSeg3),
    PROC_CALL(OpAnimApplyScrollAndPalettes),
    PROC_REPEAT(OpAnimFaceMontageVanessaGroup),
    PROC_CALL(OpAnimSetupWalkingObjWindow),
    PROC_REPEAT(OpAnimTitleFlyInSeg4),
    PROC_CALL(OpAnimApplyScrollAndPalettes),
    PROC_REPEAT(OpAnimFaceMontageGilliamGroup),
    PROC_CALL(OpAnimSetupWalkingObjWindow),
    PROC_REPEAT(OpAnimTitleFlyInSeg5),
    PROC_CALL(OpAnimApplyScrollAndPalettes),
    PROC_REPEAT(OpAnimFaceMontageColmGroup),
    PROC_CALL(OpAnimSetupWalkingObjWindow),
    PROC_REPEAT(OpAnimTitleFlyInSeg6),
    PROC_CALL(OpAnimApplyScrollAndPalettes),
    PROC_REPEAT(OpAnimFaceMontageKnollGroup),
    PROC_CALL(OpAnimSetupWalkingObjWindow),
    PROC_REPEAT(OpAnimTitleFlyInSeg7),
    PROC_CALL(OpAnimApplyScrollAndPalettes),
    PROC_REPEAT(OpAnimFaceMontageLuteGroup),
    PROC_CALL(OpAnimSetupWalkingObjWindow),
    PROC_REPEAT(OpAnimTitleFlyInSeg8),
    PROC_CALL(OpAnimApplyScrollAndPalettes),
    PROC_REPEAT(OpAnimFaceMontageDuesselGroup),
    PROC_CALL(OpAnimSetupWalkingObjWindow),
    PROC_REPEAT(OpAnimTitleFlyInSeg9),
    PROC_CALL(OpAnimApplyScrollAndPalettes),
    PROC_REPEAT(OpAnimFaceMontageKyleGroup),
    PROC_CALL(OpAnimSetupWalkingObjWindow),
    PROC_REPEAT(OpAnimTitleFlyInSeg10),
    PROC_CALL(OpAnimApplyScrollAndPalettes),
    PROC_REPEAT(OpAnimFaceMontageValterGroup),
    PROC_CALL(OpAnimSetupWalkingObjWindow),
    PROC_REPEAT(OpAnimTitleFlyInSeg11),
    PROC_CALL(OpAnimApplyScrollAndPalettes),
    PROC_REPEAT(OpAnimFaceMontageLyonGroup),
    PROC_CALL(OpAnimSetupWalkingObjWindow),
    PROC_REPEAT(OpAnimTitleFlyInSeg12),
    PROC_CALL(OpAnimApplyScrollAndPalettes),
    PROC_REPEAT(OpAnimFaceMontageBlendOut),
    PROC_REPEAT(OpAnimFadeToWhite),
    PROC_CALL(GradoOpAnim_FadeOutBgm),
    PROC_SLEEP(32),
    PROC_LABEL(99),
    PROC_CALL(OpAnimEnd),
    PROC_SLEEP(1),
    PROC_END,
};
