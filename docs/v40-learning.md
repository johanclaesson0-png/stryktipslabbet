# V38.1 / V39.1 / V40

## V38.1 – privat lokal AI
scripts/v38_local_ai.py är ett frivilligt lokalt kommando. Tre separata modellanrop (statistik, marknad, kritiker) görs till 127.0.0.1:11434 med ett redan nedladdat Ollama-model. Installera och konfigurera Ollama lokalt med molnfunktioner avstängda, välj modell efter datorns minne. Se https://docs.ollama.com/api/chat. Ingen extern AI-tjänst, proxy eller redirect i klienten. Ingen körning i GitHub Actions. Separata anrop på samma modell är inte oberoende bevis. Käll-ID kontrolleras, men textens saklighet måste granskas av en människa. Utdata hamnar endast i gitignore-skyddade private/v38/. Ingen automatisk påverkan på system.
```
python -m scripts.publish
python -m scripts.v38_local_ai --model <lokalt-modellnamn>
```
Inga verkliga AI-anrop körs i CI. Testerna använder mockad lokal modell.

## V39.1 / V40 – historisk diagnos
V19:s fasta regel återanvänds: senaste verifierade oddsobservation minst 30 minuter före spelstopp. Bara källrapporter som exakt matchar den observationen och skapats före stopp används. Ingen aktuell ligacache i historisk replay. Officiellt verifierat facit efter stopp. V40 granskar ALLA matcher och både träffade och missade spikar i den återskapade balanserade modellen. Visar indikatorgruppens observerade missar och marknadens förväntade missar, jämförelse med icke-flaggade matcher, urvalsstorlek och (minst fem omgångar) deskriptivt block-bootstrapintervall. Regler valda efter 4982 innebär efterhandsurval; detta är en utforskande historisk diagnos, inte en oberoende validering. V39:s prospektiva arkiv hålls separat. Ingen automatisk justering även när ett större urval finns.
Det historiska hypotetiska systemet kan skilja sig från användarens verkliga eller tidigare diskuterade system. Privat speldata används inte.
 
## Championship – privat granskning
Sean Elvidges ligadatabas: https://github.com/seanelvidge/England-football-results . Licens CC BY 4.0 inom upphovsmannens rättigheter; tredje parts villkor kan gälla. Användaren hämtar League_Results.csv lokalt enligt tillämpliga villkor. Kör:
```
python -m scripts.v37_private_championship private/League_Results.csv
```
Importkontroll jämför datum, lag, resultat, täckning och konflikter med sparad primärkälla. Endast lokalt under private/championship/audit.json. Ingen publicering eller automatisk formimport; full fixturelista saknas och måste verifieras separat. Det publika GitHub-projektet ändras inte till privat och ingen privat fil kopieras till Pages. Inga nycklar eller nya abonnemang.
