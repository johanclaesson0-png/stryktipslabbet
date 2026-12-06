# V94 – aktuell xG, leverantörsgranskning (2026-12-06)

| Kandidat | Dokumenterat | Beslut |
|---|---|---|
| Sportmonks xG Basic | Efter matchslut; Championship ID 9, Premier League 8, League One 12, League Two 14, FA Cup 24, Carabao Cup 27; tillägg från €19/mån plus basplan | Utvärdera först, inte aktiverad |
| Soccer Data | Säsongsvis täckningsendpoint med xG, lagstatistik och startelvor | Begär verklig säsongstäckning och rättigheter |
| StatsBomb Open Data | Utvalda tävlingar och säsonger för forskning | Historisk forskning; ingen bekräftad löpande Championship-täckning |
| XG Mind | Befintlig historisk källa; aktualitet mäts separat | Behåll som forskningsunderlag, inte aktuell form utan färskhetskontroll |

Källor: https://docs.sportmonks.com/v3/tutorials-and-guides/tutorials/expected/coverage
https://www.sportmonks.com/terms-of-service/
https://soccer-data.co/docs/reference/coverage/league
https://github.com/hudl/open-data

Kontroll före integration: verifiera abonnemang och aktuell säsong, 24 Championship-lag, andel avslutade matcher med xG för båda lag, faktisk fördröjning, metod och stabila ID:n. Begär uttryckligt tillstånd för lagring, bearbetning och offentlig publicering i GitHub och Pages. Sportmonks villkor begränsar vidareförmedling; ett vanligt abonnemang är inte ett generellt tillstånd för offentliga råfiler. Ingen ny nyckel, kostnad, automatisk hämtning eller publicering av tredjepartsdata införs. Ingen modelländring.
