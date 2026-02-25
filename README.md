# Arlington Metro

A live train tracker for the Orange and Silver lines between East Falls Church and Foggy Bottom, built with Python and Flask.

Train positions are pulled from the WMATA TrainPositions API and rendered as an SVG map in the browser, updating every 15 seconds. Position within each segment is derived from track circuit sequence numbers rather than arrival time estimates, giving sub-station resolution.

**Setup**

```
pip install -r requirements.txt
cp .env   # add your WMATA API key
python3 app.py
```

Then open http://localhost:5001

A free WMATA API key can be obtained at developer.wmata.com.
