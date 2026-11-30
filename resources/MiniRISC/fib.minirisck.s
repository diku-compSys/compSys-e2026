start:  
        add  r2,r0,20
        jmp  r1,r0,fib
        add  r7,r0,11
        sys
        add  r7,r0,12
        sys
        add  r7,r0,10
        sys
fib:
        add  r3,r0,2
        jcc  lt,r2,r3,end_fib
        sub  r15,r15,3
        st   r1,(r15+0)
        st   r2,(r15+1)
        sub  r2,r2,1
        jmp  r1,r0,fib
        st   r2,(r15+2)
        ld   r2,(r15+1)
        sub  r2,r2,2
        jmp  r1,r0,fib
        ld   r3,(r15+2)
        add  r2,r2,r3
        ld   r1,(r15+0)
        add  r15,r15,3
end_fib:        
        jmp  r0,r1,0

