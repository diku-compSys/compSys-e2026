#include <stdint.h>

uint16_t Mem[65536];

uint16_t Regs[16];

void simulate(uint16_t* Mem, uint16_t* Regs);
void PrintString(const char* str);
void Exit();

void init_mem(uint16_t* Mem) { // just an example. Will print fib(20). You can put a different MiniRISC program here.
    Mem[0] = 0xF200;
    Mem[1] = 0x0014;
    Mem[2] = 0xF10A;
    Mem[3] = 0x000D;
    Mem[4] = 0xF700;
    Mem[5] = 0x000B;
    Mem[6] = 0xA000;
    Mem[7] = 0xF700;
    Mem[8] = 0x000C;
    Mem[9] = 0xA000;
    Mem[10] = 0xF700;
    Mem[11] = 0x000A;
    Mem[12] = 0xA000;
    Mem[13] = 0xF300;
    Mem[14] = 0x0002;
    Mem[15] = 0xE223;
    Mem[16] = 0x002A;
    Mem[17] = 0xFFF1;
    Mem[18] = 0x0003;
    Mem[19] = 0xF1F9;
    Mem[20] = 0x0000;
    Mem[21] = 0xF2F9;
    Mem[22] = 0x0001;
    Mem[23] = 0xF221;
    Mem[24] = 0x0001;
    Mem[25] = 0xF10A;
    Mem[26] = 0x000D;
    Mem[27] = 0xF2F9;
    Mem[28] = 0x0002;
    Mem[29] = 0xF2F8;
    Mem[30] = 0x0001;
    Mem[31] = 0xF221;
    Mem[32] = 0x0002;
    Mem[33] = 0xF10A;
    Mem[34] = 0x000D;
    Mem[35] = 0xF3F8;
    Mem[36] = 0x0002;
    Mem[37] = 0x0223;
    Mem[38] = 0xF1F8;
    Mem[39] = 0x0000;
    Mem[40] = 0xFFF0;
    Mem[41] = 0x0003;
    Mem[42] = 0xF01A;
    Mem[43] = 0x0000;
}

void init_regs(uint16_t* Regs) {
  Regs[0] = 0;       // should appear always as 0
  Regs[15] = 0xFFFF; // stack pointer, should point to end of memory
}

void main() {
  init_mem(Mem);
  init_regs(Regs);
  simulate(Mem, Regs);
  // don't come her, but if we do
  PrintString("Simulation went to 0\n");
  Exit();
}

// little helpers
void syscall();
int eval_condition(int condition, uint16_t x, uint16_t y);

// Called one insn at a time to simulate it.
uint16_t simulate_insn(uint16_t PC, uint16_t* Mem, uint16_t* Regs) {

    uint16_t IR = Mem[PC];
    int d = 0xF & (IR >> 8);
    int a = 0xF & (IR >> 4);
    int b = 0xF & IR;
    int c = d;
    uint16_t NextPC = PC + 1;
    switch (IR >> 12) {
      case 0: Regs[d] = Regs[a] + Regs[b]; break;
      case 1: Regs[d] = Regs[a] - Regs[b]; break;
      case 2: Regs[d] = Regs[a] & Regs[b]; break;
      case 3: Regs[d] = Regs[a] | Regs[b]; break;
      case 4: Regs[d] = Regs[a] ^ Regs[b]; break;
      case 5: Regs[d] = Regs[a] << Regs[b]; break;
      case 6: Regs[d] = ((int16_t)Regs[a]) >>  Regs[b]; break;;
      case 7: Regs[d] = Regs[a] >> Regs[b]; break;
      case 8: Regs[d] = Mem[Regs[a] + Regs[b]]; break;
      case 9: Mem[Regs[a] + Regs[b]] = Regs[d]; break;
      case 0xA: syscall();
      case 0xB: case 0xC: break; case 0xD: break; // nop
      case 0xE: 
        NextPC = PC+2;
        if (eval_condition(c, Regs[a], Regs[b])) {
          uint16_t IR2 = Mem[PC+1];
          NextPC = IR2;
        }
        break;
      case 0xF: {
        uint16_t IR2 = Mem[PC+1]; NextPC = PC+2;
        switch (b) {
          case 0: Regs[d] = Regs[a] + IR2; break;
          case 1: Regs[d] = Regs[a] - IR2; break;
          case 2: Regs[d] = Regs[a] & IR2; break;
          case 3: Regs[d] = Regs[a] | IR2; break;
          case 4: Regs[d] = Regs[a] ^ IR2; break;
          case 5: Regs[d] = Regs[a] << IR2; break;
          case 6: Regs[d] = ((int16_t)Regs[a]) >> IR2; break;
          case 7: Regs[d] = Regs[a] >> IR2; break;
          case 8: Regs[d] = Mem[Regs[a] + IR2]; break;
          case 9: Mem[Regs[a] + IR2] = Regs[d]; break;
          case 0xA: if (d) Regs[d] = NextPC; NextPC = Regs[a] + IR2; break;
        }
      }
    }
    Regs[0] = 0; // r0 is always zero!
    return NextPC;
}

// little helper function for conditional jumps
int eval_condition(int condition, uint16_t x, uint16_t y) {
  switch(condition) {
    case 0 : return x == y;
    case 1 : return x != y;
    case 2 : return (int16_t)x < (int16_t)y;
    case 3 : return (int16_t)x >= (int16_t)y;
    case 4 : return x < y;
    case 5 : return x >= y;
  }
  return 0;
}

// Type of function simulating an instruction
typedef uint16_t (*sim_func)(uint16_t, uint16_t*, uint16_t*);

// Installed simulator functions - one entry for each possible instruction start address
sim_func simulators[65536];

// Simulator main loop

int initialization_limit = 0;
void simulate(uint16_t* Mem, uint16_t* Regs) {
  uint16_t PC = 0;
  do {
    // initialize any needed part of the 'simulators' table
    while (initialization_limit <= PC) {
      simulators[initialization_limit++] = &simulate_insn;
    }
    PC = (*simulators[PC])(PC, Mem, Regs);
  } while (PC); // jumping to 0 terminates...
}


//-------- Syscalls ------------

#if 0
// variant for CompSys simulator compiled with CompSys cross-compiler

#include "lib.h"
void PrintString(const char* str) { print_string(str);  }
void PrintNL() { PrintString("\n"); }
void PrintInt(int n) {
    char buffer[20]; // more than plenty
    uns_to_str(buffer, n);
    print_string(buffer);
}
void Exit() { terminate(-1); }

#else

// variant for running without simulation
#include <stdlib.h>
#include <stdio.h>
void PrintNL() { printf("\n"); }
void PrintInt(int num) { printf("%d", num); }
void PrintString(const char* str) { printf("%s", str); }
void Exit() { exit(-1); }
#endif


void syscall() {
  switch (Regs[7]) {
    case 12: PrintNL(); break;
    case 11: PrintInt(Regs[2]); break;
    case 10: PrintString("Exit called\n"); Exit(); break;
    default: PrintString("Unknown syscall\n"); Exit(); break;
  }
}


