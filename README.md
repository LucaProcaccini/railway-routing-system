# Railway Routing System 

[![Python Version](https://img.shields.io/badge/python-3.8%2B-blue.svg)](https://www.python.org/)
[![Pandas](https://img.shields.io/badge/pandas-data_engineering-150458.svg)](https://pandas.pydata.org/)
[![Matplotlib](https://img.shields.io/badge/matplotlib-visualization-11557c.svg)](https://matplotlib.org/)

**Railway Routing System** è un motore algoritmico progettato per risolvere problemi di logistica ferroviaria. Sviluppato come progetto accademico per il corso di *Ottimizzazione su reti*, il software automatizza la pianificazione, l'ottimizzazione e la validazione dei turni del personale viaggiante, garantendo il rigoroso rispetto dei vincoli contrattuali legati alle pause pasto.

---

##  Caratteristiche Principali

* **Multi-Break Stateful Dijkstra:** Un'implementazione custom dell'algoritmo di Dijkstra che esplora uno spazio degli stati multidimensionale. Il motore non ottimizza solo il tempo di percorrenza, ma traccia dinamicamente il soddisfacimento dei vincoli logistici (pause legali) durante la ricerca.
* **Data Engineering (ETL) su GTFS:** Pipeline dati che utilizza la vettorializzazione tramite `pandas` per elaborare l'orario ferroviario riducendo l'occupazione di memoria.
* **Smart Window Localization:** Rilevamento automatico delle finestre di pasto (Pranzo/Cena) e calcolo intelligente dei margini temporali in base alla tipologia di missione.
* **Supporto Multi-Scenario:**
  * **Standard:** Spostamento logistico da una stazione S a una stazione T.
  * **Pull-Out:** Uscita dal deposito e presa in servizio.
  * **Pull-In:** Rientro al deposito al termine del turno lavorativo.
* **Visualizzazione Dinamica:** Generazione automatizzata di diagrammi di Gantt per la rappresentazione visiva dei blocchi di marcia, attesa e pausa.
* **Interoperabilità JSON:** Esportazione dei percorsi validati in un formato dati strutturato.

---

## Struttura del Progetto

Il codice è organizzato in moduli per garantire la massima manutenibilità e scalabilità:

```text
railway-routing-system/
│
├── gtfs_to_json.py      # Trasformazione dei dati GTFS in topologia JSON
├── main.py              # Entry point e orchestratore dell'intero flusso
├── graph.py             # Costruzione topologica dei grafi (Forward/Reverse)
├── routing.py           # Logica degli scenari e gestione del meccanismo di fallback
├── algorithms.py        # Cuore matematico
├── validation.py        # Regole di business e validazione intersezioni temporali
├── visualization.py     # Rendering grafico dei diagrammi di Gantt
├── export.py            # Serializzazione dei risultati in formato JSON
├── utils.py             # Funzioni di supporto e formattazione temporale
└── README.md            # Documentazione del progetto
```

## Prerequisiti e Installazione


**1. Installazione delle dipendenze**

Assicurati di avere le librerie necessarie installate tramite pip:
```bash
pip install pandas matplotlib
```

**2. Preparazione dei dati**

Inserisci i file GTFS (`stops.txt`, `trips.txt`, `stop_times.txt`) nella cartella di lavoro *data*.

---

## Utilizzo

L'esecuzione del sistema avviene in due passaggi:

### Fase 1: Elaborazione Dati (ETL)
Esegui lo script per trasformare i dati grezzi GTFS nel formato ottimizzato per il grafo:
```bash
python gtfs_to_json.py
```
*Verrà generato il file json di input, è possibile modificarlo per testare le diverse casistiche (standard, inizio_turno e fine_turno), cambiare gli orari e le stazioni di partenza/arrivo.*

### Fase 2: Calcolo del Routing
Avvia il motore principale per calcolare il turno e generare l'output:
```bash
python main.py
```
*Il sistema mostrerà i log a terminale, aprirà la visualizzazione del diagramma di Gantt e salverà i dati in `exported_shift.json`.*

---
## Configurazione dei Parametri di Input

Per testare diversi casi operativi, è necessario modificare i parametri di input. 

Ecco un esempio della struttura dei parametri (`shift_constraints`):

```json
"shift_constraints": {
    "scenario": "standard",
    "depot_station": "Milano Centrale",
    "start_station": "Como Lago",
    "arrival_at_S": "10:30",
    "end_station": "Varese",
    "departure_from_T": "18:00"
}
```


I parametri di input si possono modificare in due modi:

1. **Modifica a Monte (Pre-ETL):** Si possono impostare le regole di base e i vincoli prima di eseguire lo script `gtfs_to_json.py`, cambiando i parametri desiderati all'interno del file.
2. **Modifica a Valle (Test Rapidi sul JSON):** Se si desidera semplicemente cambiare l'orario del turno o le stazioni di origine/destinazione per fare una prova al volo, **non è necessario ricalcolare il grafo**, è sufficiente aprire il file generato `trenord_routing_input.json`, modificare i valori all'interno del blocco `"shift_constraints"`, salvare e lanciare `main.py`.

**Guida ai parametri principali:**

* **`scenario`**: Definisce la logica di instradamento (`standard`, `inizio_turno`, `fine_turno`).
* **`depot_station` /`start_station` / `end_station`**: Nomi esatti delle stazioni di deposito, partenza e destinazione.
* **`arrival_at_S` / `departure_from_T`**: La finestra temporale del turno (es. "10:30" - "18:00"). 

**Modifica rapida per gli scenari inizio/fine turno:**
* **Per `inizio_turno` (Depot -> T):**
    * `scenario`: `"inizio_turno"`
    * `depot_station`: Il nome del deposito.
    * `end_station`: La stazione in cui si prende servizio.
    * `departure_from_T`: Orario limite per arrivare in T.

* **Per `fine_turno` (S -> Depot):**
    * `scenario`: `"fine_turno"`
    * `depot_station`: Il nome del deposito.
    * `start_station`: La stazione in cui si termina il servizio.
    * `arrival_at_S` : Orario di arrivo alla stazione S.


## 👤 Autore

**Luca Procaccini** - *Progetto realizzato per il corso di Ottimizzazione su reti.*

