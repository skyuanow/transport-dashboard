from datetime import datetime
from dotenv import load_dotenv
from google.transit import gtfs_realtime_pb2

import requests, os, zipfile, io, pandas as pd

# API Key 
load_dotenv()
api_key = os.environ.get('API_KEY')
waterloo_plat1 = 2017077

def writeScehdule():
    url = 'https://api.transport.nsw.gov.au/v2/gtfs/schedule/metro' 
    headers = {"Accept": 'application/octet-stream', "Authorization": api_key } 
    response = requests.get(url, headers=headers) 
    if response.status_code != 200: 
        print(f"Request failed with status code {response.status_code}") 
        print(response.text) 
        
    with zipfile.ZipFile(io.BytesIO(response.content)) as z: 
        z.extractall("gtfs_metro") 
        print("Files extracted to 'gtfs_metro/'")

def fetchSchedule():
    if not os.path.isdir("gtfs_metro/"): writeScehdule()

    stop_times = pd.read_csv("gtfs_metro/stop_times.txt")
    trips = pd.read_csv("gtfs_metro/trips.txt")
    calendar = pd.read_csv("gtfs_metro/calendar.txt")

    # Filter for today's services only
    today = datetime.now().strftime("%A").lower()
    valid_services = calendar[calendar[today] == 1]['service_id']
    trips_today = trips[trips['service_id'].isin(valid_services)]

    current_time = datetime.now().strftime("%H:%M:%S")
    scheduled = stop_times[stop_times["stop_id"] == waterloo_plat1].copy()
    scheduled = scheduled[scheduled["departure_time"] >= current_time]
    scheduled = scheduled.merge(trips_today[["trip_id", "route_id", "service_id"]], on="trip_id", how="inner")
    scheduled = scheduled.drop_duplicates(subset=["departure_time", "route_id"])

    return scheduled

def getRealTime():
    url_realtime = 'https://api.transport.nsw.gov.au/v2/gtfs/realtime/metro'
    headers = {"Accept": 'application/x-google-protobuf',
                "Authorization": api_key
    }
    response = requests.get(url_realtime, headers=headers)

    feed = gtfs_realtime_pb2.FeedMessage()
    feed.ParseFromString(response.content)

    if response.status_code != 200:
        print(f"Request failed with status code {response.status_code}")
        print(response.text)

    updates = []
    for entity in feed.entity:
        if entity.HasField("trip_update"):
            trip_id = entity.trip_update.trip.trip_id
            for stu in entity.trip_update.stop_time_update:
                updates.append({
                    "trip_id": trip_id,
                    "stop_id": int(stu.stop_id),
                    "realtime_departure": datetime.fromtimestamp(stu.departure.time).strftime("%H:%M:%S") if stu.HasField("departure") else None,
                    "delay_sec": stu.departure.delay if stu.HasField("departure") else None
                })

    realtime_df = pd.DataFrame(updates)
    merged = scheduled.merge(realtime_df, on=["trip_id", "stop_id"], how="left")
    print(merged)

    merged = merged.sort_values("departure_time")
    merged["delay_min"] = merged["delay_sec"] / 60
    stops = pd.read_csv("gtfs_metro/stops.txt")

    print(f"Next departures from {stops.loc[stops['stop_id']==waterloo_plat1, 'stop_name'].iloc[0]}:")
    print(merged[["departure_time", "realtime_departure", "delay_min", "trip_id", "route_id"]].head(20))

scheduled = fetchSchedule()
getRealTime()
