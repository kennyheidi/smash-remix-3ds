#include <ft/fighter.h>
#include <sc/scene.h>
#include "native_controls.h"
static FTStruct* cstickFighter;
static unsigned cstickAttack;
static int localHuman(FTStruct* fp){return fp->pkind==nFTPlayerKindMan&&fp->input.controller==&gSYControllerDevices[0];}
extern sb32 __real_ftCommonAttackLw4CheckInterruptSquat(GObj*);
sb32 __wrap_ftCommonAttackLw4CheckInterruptSquat(GObj* fighter){
    /* The original crouch interrupt requires an animation flag in addition
     * to a fresh downward flick. A C-stick flick is an explicit smash even
     * after the Circle Pad has held crouch past that animation window. Keep
     * the ordinary eligibility/item checks and never alter crouch's union. */
    FTStruct* fp=ftGetStruct(fighter);
    if(native_cstick_mode==CSTICK_MODE_SMASH&&localHuman(fp)&&fp==cstickFighter&&cstickAttack==CSTICK_DOWN)
        return ftCommonAttackLw4CheckInterruptCommon(fighter);
    return __real_ftCommonAttackLw4CheckInterruptSquat(fighter);
}
int port_enhancement_tap_jump_disabled(int player){
    if((unsigned)player>=4||!gSCManagerBattleState)return 0;
    GObj* g=gSCManagerBattleState->players[player].fighter_gobj;
    return g&&localHuman(ftGetStruct(g))&&(native_tap_jump_disabled||native_cstick_jump_guard);
}
void nativeControlsApplyFighter(void* fighter){
    FTStruct* fp=ftGetStruct((GObj*)fighter);
    static unsigned pending,scene=~0u;
    unsigned current=gSCManagerSceneData.scene_curr;
    if(!localHuman(fp))return;
    cstickFighter=NULL;cstickAttack=0;
    if(scene!=current){pending=0;scene=current;}
    if(fp->is_control_disable||gSCManagerBattleState->game_status!=1){pending=0;return;}
    native_cstick_jump_ready=8;
    if(native_cstick_mode==CSTICK_MODE_JUMP){pending=0;return;}
    if(native_cstick_direction)pending=native_cstick_direction;
    if(!pending)return;
    cstickFighter=fp;cstickAttack=pending;
    /* Apply after the engine samples normal inputs. SMASH is a full flick
     * (stick 80, fresh tap). TILT is a light one (stick 40, stale tap so
     * smash interrupts miss). Circle Pad / held A cannot override this. */
    {
        int smash=native_cstick_mode==CSTICK_MODE_SMASH,mag=smash?80:40;
        fp->input.pl.stick_range.x=pending==CSTICK_RIGHT?mag:pending==CSTICK_LEFT?-mag:0;
        fp->input.pl.stick_range.y=pending==CSTICK_UP?mag:pending==CSTICK_DOWN?-mag:0;
        fp->tap_stick_x=fp->tap_stick_y=smash?1:FTINPUT_STICKBUFFER_TICS_MAX;
    }
    fp->input.pl.button_hold|=fp->input.button_mask_a;
    fp->input.pl.button_tap|=fp->input.button_mask_a;
    native_cstick_jump_guard=pending==CSTICK_UP;
    /* Preserve direction during the original hitlag input buffer only. */
    if(!fp->hitlag_tics)pending=0;
}
