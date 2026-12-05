# V41 – veckoprocess

Fas bestäms relativt officiellt spelstopp i UTC, inte antagen lördagstid. Befintlig insamling körs enligt GitHub-schemat :17/:47, med eventuell köfördröjning.

| Tid kvar | Fas |
|---|---|
| Mer än 72 h | Grundanalys |
| 24–72 h | Komplettera luckor |
| 2–24 h | Fördjupad granskning |
| 30 min–2 h | Slutgranskning |
| 0–30 min | Sista kontroll |
| Efter stopp | Inväntar facit eller efterhandsuppföljning |

Fas betyder att kontrollen ska göras, inte att samtliga källor är kompletta. V41 kontrollerar identitet, källhash, observationstid, rapporttid, täckning och luckor i V35/V36/V38. Data äldre än 120 minuter långt före stopp respektive 60 minuter inom 24 timmar blockerar komplett status. Aktuell publicering varnas i webbläsaren om bygget är äldre än 90 minuter. Stängd kupong får inte återgå till förhandsläge. Inga nya externa API-anrop; V37:s reservkällor och rättighetsspärrar kvarstår. Lokal AI/Championship körs inte i publikt CI.

Varje fas sparar första och senaste verkliga förhandsrapport per kupong i data/v41/archive/. En arkiverad rapport kan vara blockerad eller ofullständig. Missad fas redovisas som saknad, inte efterhandsfylld. Arkivstatus syns vid nästa byggning när tidigare rapport har sparats. Befintlig push-rutin kan vid konflikt inte spara data; detta redovisas inte som bekräftat arkiv förrän filen återlästs. V40 används först med officiellt verifierat facit. Inga sannolikheter eller system ändras.

V42 ska validera modell- och indikatorfaktorer separat med förregistrerade kriterier. V41 är arbetsflödesövervakning och inte en ny prognosmodell.

Separat read-only heartbeat-jobb körs timvis enligt :12 och kan även startas manuellt. Det läser publicerad rapport och kupong, kontrollerar identitet och ålder, och markerar GitHub-jobbet rött vid avvikelse. Det garanterar inte att en ny kupong upptäcks av källan eller att en separat avisering når användaren. Ingen notifiering har lagts till utanför GitHub.
