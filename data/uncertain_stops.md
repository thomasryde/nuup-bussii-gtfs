# Uncertain Bus Stop Locations

These stops need manual verification. Interpolated positions based on surrounding known stops.

## Narsankaaq (Route 3)
- Between: Nunggarut (64.1849, -51.7042) and Illorput (64.1808, -51.7066)
- Estimated midpoint: https://www.google.com/maps?q=64.1828387,-51.7053811
- Schedule: 2min after Nunggarut, 1min before Illorput

## 39. Napasuliaq (Route 3, X3)
- Between: Isertitsiviit (64.2006, -51.6642) and Air Greenland adm. (64.1903, -51.6712)
- Estimated midpoint: https://www.google.com/maps?q=64.1954069,-51.6677036
- Schedule: 2min after Isertitsiviit, 2min before Air Greenland adm.

## 69. Qernertanut stop 1 (Route X3 only)
- Between: Maligiaq (64.1840, -51.6980) and Nigerleq (64.1779, -51.7123)
- Estimated: https://www.google.com/maps?q=64.1824772,-51.7016141
- Schedule: 3min after Maligiaq

## 70b. Qernertanut stop 2 (Route X3 only)
- Between: Qernertanut stop 1 and Qernertanut stop 3
- Estimated: https://www.google.com/maps?q=64.1809451,-51.7051795
- Schedule: 1min after stop 1

## 70. Qernertanut stop 3 (Route X3 only)
- Between: Qernertanut stop 2 and Nigerleq (64.1779, -51.7123)
- Estimated: https://www.google.com/maps?q=64.1794131,-51.7087449
- Schedule: 2min after stop 2, 3min before Nigerleq

## Notes
- Route X3 only runs 2 trips/day weekdays (06:18 and 15:48). The Qernertanut stops may not even be real stops — they could just be timing points.
- To verify via API polling: Route X3 trip 1 passes Qernertanut stops ~06:38-06:41, Route 3 passes Narsankaaq ~various times.
