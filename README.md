This repository's purpose is to collect SDR data to make decisions based on them.

Some considerations need to be done about some of the manufacturers:

## Analog devices

For now, Analog devices aren't fully featured in this repo.
We don't have an immediate need for it, since all modules from Analog are one of:
1. SOM (System On Module), which means you need an external carrier card;
2. Carrier card (connects on SOM);
3. Daughter card, which means you need an external mezzanino with fgpa;
4. PLUTO, a self contained SDR, requiring no other modules to work.

As such, we don't need to have a script to include a single SDR.

## Epiqsolutions

Epiqsolutions seems to be way too overpriced to even consider. They have integrated GPU on some SDRs,
so could be interesting. Some boards even use analog devices's products. Need to buy software license to
run on them.

## Pervices

Costly as f#ck

## GridRF

Seems to only have 1 SDR product, GNU Radio website says it can be bought on AliBaba.
No one is selling it, however.


### To consider:

comparação em
https://www.crowdsupply.com/microphase-technology/antsdr-e200
