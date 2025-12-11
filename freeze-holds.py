import csv
import json
import requests
from datetime import datetime
import base64
import psycopg2
import logging

# where to store logs from this script - update filename as needed and logging.info's with any information you'd like to see output
logging.basicConfig(filename='freezeHolds.log', encoding='utf-8', format='%(levelname)s:%(message)s', level=logging.INFO)

# Sierra database credentials here:
conn = psycopg2.connect(
    database = [insert database], 
    user = [insert SQL user], 
    host= [insert host],
    password = [insert SQL user password],
    port = [insert port]
)

# Sierra API key & secret here:
SIERRA_API_KEY = [insert API key]
SIERRA_API_KEY_SECRET = [insert API secret]

SIERRA_API_HOST = [insert api host name]
BASE_PATRON_URI = '/iii/sierra-api/v6/patrons'
AUTH_URI = '/iii/sierra-api/v6/token'

auth_url = SIERRA_API_HOST + AUTH_URI
key_secret = SIERRA_API_KEY + ':' + SIERRA_API_KEY_SECRET
data_bytes = key_secret.encode("utf-8")
base64_bytes = base64.b64encode(data_bytes)
base64_string = base64_bytes.decode('utf-8')
auth_headers = {
    'Accept': 'application/json', 
    'Authorization': 'Basic ' + base64_string,
    'Content-Type': 'application/x-www-form-urlencoded'
}
grant_type = 'client_credentials' 

def getBearerToken():
    auth_response = requests.post(auth_url, headers = auth_headers, data = grant_type)
    access_token = auth_response.json()['access_token']
    return {
        'Accept': 'application/json', 
        'Authorization': 'Bearer ' + access_token,
        'Content-Type': 'application/json', 
        'Connection':'close',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/116.0.0.0 Safari/537.36'
    }

def findHoldsToFreeze():
    cur = conn.cursor()
    query = """[insert SQL query to find holds to be frozen - must include hold id at minimum, patron record optionally]"""
    cur.execute(query)
    columns = cur.description
    result = []
    for value in cur.fetchall():
        tmp = {}
        for (index,column) in enumerate(value):
            tmp[columns[index][0]] = column
        result.append(tmp)
    
    return result

current_date = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
output_file = f"holdsFrozen_{current_date}.csv"

def writeToCsv(data, file_path):
    try:
        with open(file_path, mode='w', newline='', encoding='utf-8') as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=data[0].keys())
            writer.writeheader()
            writer.writerows(data)
        logging.info(f"Data successfully written to {file_path}")
    except Exception as e:
        logging.warning(f"Error writing to CSV: {e}")

def freezeHolds(list):
    logging.info(f"Freezing holds...")
    successes = 0
    failures = 0
    request_headers = getBearerToken()
    for hold in list:
        try:
            if hold["id"]:
                params = { 
                    'fields': ['canFreeze']
                }
                # not all holds can be frozen (see https://documentation.iii.com/sierrahelp/Default.htm#sgwpac/sgwpac_patron_modify_holds.html#freezing_requests), so check API first if it is freezable
                check_freezable_url = SIERRA_API_HOST + BASE_PATRON_URI + "/holds/" + str(hold["id"])
                check_freezable_response = requests.get(check_freezable_url, headers = request_headers, params = params)
                if check_freezable_response.status_code == 200:
                    if check_freezable_response.json()["canFreeze"] == True: 
                        holdBody = {
                            "freeze": True
                        }
                        freeze_hold_url = SIERRA_API_HOST + BASE_PATRON_URI + "/holds/" + str(hold["id"])
                        freeze_hold_response = requests.put(freeze_hold_url, headers = request_headers, data = json.dumps(holdBody))
                        successes += 1
                        if freeze_hold_response.status_code != 204:
                            logging.warning(f"Failed to update hold {hold["id"]} for {hold["patron_record"]}: {freeze_hold_response.text}")
                            failures += 1
                    else:
                        logging.info(f"Hold cannot be frozen: {hold["id"]} for {hold["patron_record"]}")
        except Exception as e:
            logging.warning(f"Error during update: {e}")
    logging.info(f"Holds successfully updated: {successes}")
    logging.info(f"Holds not updated: {failures}")

# main function goes here, broken down into whichever steps are needed: 
if __name__ == "__main__":
    logging.info(f"Job starting...{datetime.now()}")
    # find all holds to freeze via a SQL query
    holdsToFreeze = findHoldsToFreeze()
    if len(holdsToFreeze):
        # write results of sql query to time stamped csv file so we can thaw only these specific holds later if needed
        writeToCsv(holdsToFreeze, output_file)
        # loop through records and update via API
        freezeHolds(holdsToFreeze)
    else:
        logging.info(f"No holds found to freeze")

conn.close()
logging.info(f"Job completed...{datetime.now()}")
