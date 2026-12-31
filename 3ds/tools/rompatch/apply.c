/* Runs the console's rebuild code on this computer: apply rom.patch rom.z64 folder */
#include "rom_patch.h"
#include <stdio.h>
int main(int argc,char** argv){
    if(argc!=4)return 2;
    int e=romPatchApply(argv[1],argv[2],argv[3],NULL);
    if(e)printf("rebuild failed: %d\n",e);
    return e;
}
