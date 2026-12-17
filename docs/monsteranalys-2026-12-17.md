# Mönsteranalys av insamlad historik – 17 december 2026

Utforskande. Inga vikter eller publicerade sidor ändras. Siffrorna återskapas
med `scripts/p3_patterns.py`; aggregat finns i `data/research/p3-patterns.json`.

Källor: TipsAudit Public Track Record (TIPSAUDIT LLC, CC BY 4.0), XG Mind Data
Engine (doi:10.7910/DVN/IJ84J8, CC BY 4.0 enligt utgivaren), English Football
League Data (Sean Elvidge, CC BY 4.0) och repositoryts kupongarkiv.

## Odds (9 593 matcher, 11/6–30/11 2026, Pinnacle)

- Stängningsodds är bättre än öppningsodds (Brier −0,0032, 95 % −0,0043 till −0,0020).
- Proportionell normalisering (dagens baslinje) underskattar klara favoriter:
  hemmafavoriter ≥60 % vann 73,5 % mot 69,1 %. Power och Shin ger något lägre
  log loss (−0,0005, intervallet under noll).
- Kryss träffar oddsens sannolikhet: 25,2 mot 25,3 %. Ligors kryssavvikelse
  upprepas inte mellan perioder (korrelation −0,04, 56 ligor).
- Favoriter vars odds stärkts ≥3 enheter vann 56,6 mot 54,2 % enligt
  stängningsoddsen (z 2,4; samma riktning i båda perioderna). Hypotes: ett av
  många test.

Urvalet är källans egna loggade matcher, inte alla matcher, och gäller inte
Svenska Spels odds.

## xG (16 091 testmatcher, juli 2024–november 2026)

- xG-skillnad ovanpå resultat-Elo förbättrar Brier med 0,0047 (95 %
  0,0034–0,0061), mycket mer än målskillnad (0,0006).
- Ovanpå stängningsodds tillför xG inget (2 143 testmatcher; något sämre).
- Över- eller underprestation mot xG tillför inget utöver xG.

Jämförelsen mot odds bygger på exakt namnmatchning (3 571 kopplade matcher) och
kördes som separat engångskontroll.

## Kuponghistorik (262 omgångar; utdelning 267)

- Antalet kryss i en kupong säger inget om nästa (korrelation −0,02).
- Median för 13 rätt: 1,12 Mkr med högst 3 hemmasegrar, 64 000 kr med minst 8.
  Känt först i efterhand.

## Experter (sparade tips, delvis insamlade i efterhand)

398 mänskliga 1X2-tips: 47 % rätt, kryss valt i 10 % av tipsen. Urvalet mot
odds är för litet (16 matcher) för en slutsats.

## Att pröva framåt, förregistrerat

1. Power-normalisering parallellt med baslinjen på frysta Svenska Spel-odds.
2. Oddsrörelse ≥3 enheter som signal utöver senaste odds.
