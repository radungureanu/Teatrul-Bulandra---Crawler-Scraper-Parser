# Caiet de sală · Teatrul „Lucia Sturdza Bulandra”

**Ungureanu Radu-Ionut și Tita Andrei Dragos** · ETTI · grupa **443B** · Proiectul 2

Aplicația permite căutarea spectacolelor din repertoriu și consultarea programului după lună și sală. Crawlerul colectează fișele, afișele și reprezentațiile de pe [site-ul Teatrului Bulandra](https://www.bulandra.ro/). Interfața folosește baza SQLite și afișele salvate local.

## Pornire

1. Instalează **Python 3.12** dacă nu este deja disponibil.
2. Clonează repository-ul sau extrage întreaga arhivă ZIP. Deschide un terminal în directorul care conține `start.py`.
3. Rulează comanda pentru sistemul tău.

   | macOS / Linux | Windows |
   | --- | --- |
   | `python3 start.py` | `py -3.12 start.py` |

4. Deschide **[http://127.0.0.1:5000](http://127.0.0.1:5000)**. Lasă terminalul deschis cât timp folosești aplicația. Pentru oprire, apasă **Ctrl+C**.

Lansatorul încarcă bibliotecile direct din `dependente.zip`. Prima pornire și testele funcționează offline. Pachetul include baza populată și afișele. Dacă folosești un mediu virtual cu biblioteci instalate separat, poți rula în acel mediu `python -m pip install -r requirements.txt`, apoi `python app.py`.

## Actualizare și teste

Din același director, într-un al doilea terminal dacă interfața este deschisă:

| Operație | macOS / Linux | Windows |
| --- | --- | --- |
| Sincronizează repertoriul și programul cu site-ul teatrului | `python3 start.py update` | `py -3.12 start.py update` |
| Rulează testele automate | `python3 start.py test` | `py -3.12 start.py test` |

Actualizarea necesită internet și drept de scriere în `data/`. Fiecare comandă `update` execută o sincronizare. După mesajul „Import încheiat”, reîncarcă pagina în browser. Testele folosesc o bază temporară și afișează `OK` la finalul unei rulări reușite.

Pentru sincronizare periodică, aceeași comandă poate fi programată cu cron sau cu Task Scheduler. Folosește calea absolută către Python și către `start.py`, urmată de `update`.

## Consultarea datelor incluse

În **Repertoriu**, caută `arta` și deschide fișa **ARTĂ**. În **Program**, selecția implicită afișează reprezentațiile viitoare față de ora Bucureștiului. Pentru a consulta întreaga ediție din arhivă, alege **Toate datele colectate** și apasă **Aplică**.

Arhitectura, schema bazei de date, demonstrația funcțională și sursele sunt în [Documentatie.pdf](Documentatie.pdf).
