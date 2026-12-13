# Lagos Harbour Tide Predictor

The Streamlit app reconstructs astronomical water levels from declared station
harmonic constants. The bundled example uses UHSLC Lagos-C (233c) coefficients
fitted to 1993–1994 hourly observations, referenced to historical tide staff
zero. The app with this example covers the 1995 UTC holdout. The historical
audit reported 0.08975 m RMSE and −0.03546 m bias over 7,034 matched hours, with
errors calculated as predicted minus observed.

## Run

The audit and application checks use Python 3.12.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
streamlit run app.py
```

Select WAT or UTC for date and time input and tables. The chart and CSV use UTC
and the CSV includes explicit offsets and the station, height reference and
coefficient provenance. The tide table interval controls output sampling. High
and low waters are computed independently from five-minute brackets and refined
against the astronomical curve. This is numerical event refinement. Modern
observed high and low water errors still require independent validation.

## Station constants and conventions

Set `LAGOS_TIDE_STATION` to a station JSON path before launching the app to
use a documented fit. Follow the schema in
[`data/lagos_c_historical.json`](data/lagos_c_historical.json). Supply a station
ID, latitude, datum, mean level in metres, fitting provenance, and unique UTide
constituent identities with amplitudes in metres and Greenwich phase lags in
degrees. The engine requires explicit timestamp offsets and the
`UTide-0.3.1 exact Greenwich phase lag` convention. It uses UTide's catalog
and synthesis factors at each instant, including exact equilibrium arguments
and catalog-specific nodal corrections. The supported latitude range is
5° ≤ |latitude| ≤ 90°.

The original implementation is preserved in Git at
[`ea14a74`](https://github.com/giginya/lagos-tide-predictor/tree/ea14a74975b8f58831457a24579e6c441e6ada20).
Its coefficient provenance, phase convention and datum were unresolved in the
12 December 2026 audit. A contemporary hydrographic product requires a
documented station fit, independent validation and an approved vertical
reference. Regional cotidal and co-amplitude charts additionally require
spatial controls and independent validation.
