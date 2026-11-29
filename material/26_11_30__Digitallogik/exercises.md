# Øvelsesopgaver til 30/11 - Digitallogik


## WARM UP

Tag nogle dybe åndedrag :-)



1. Gå til "nandgame.com" og løs opgaver der. Det er skide godt.
   Prøv at se hvor langt I kan komme, dog ikke længere end til og med
   "switching"


## Øvelser til tidligere/andet materiale

2. MiniRISC:
    1. Klon kursets repo (hvis du ikke allerede har gjort det - hvis du har gjort det, pull)
    2. Find MiniRISC indhold under resources/MiniRISC
    3. C-programmet "interpreter.c" er en fortolker af MiniRISC. Læs og forstå programmet.
       (sammenhold med beskrivelsen af instruktionssættet i "minirisc-isa.md")
    4. Oversæt programmet til afvikling på din maskine. Kør det. Tjek at det udskriver
       fib(20)
    5. I linie 162 er der en #if 0. Lav det om til en #if 1. Nu er fortolkeren konfigureret
       til brug med krydsoversætteren. Hvis du prøver at oversætte som før vil du få fejl.
    6. Brug kursets krydsoversætter til risc-v. Simuler derefter det oversatte program med kursets
       risc-v simulator. Tjek at der udskrives fib(20) .. igen.
    7. Tillykke! Du har netop simuleret en risc-v maskine der kørte en MiniRISC-simulator der simulerede 
       en MiniRISC maskine der kørte fibonacci. Læn dig tilbage og nyd følelesen.

Eventuelle overskydende opgaver fra tidligere vedr den simple maskine.

Gå lidt længere med opgaver fra nandgame.com til og med opbygning af en adder.

COD A.5


