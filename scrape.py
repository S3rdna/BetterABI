# scraping
from bs4 import BeautifulSoup as bs
import requests

# sqlite DB
import sqlite3
import hashlib

## gcal
from google.oauth2 import service_account
from googleapiclient.discovery import build

import os 


def create_event(data):
    # setup creds 
    SCOPES = ['https://www.googleapis.com/auth/calendar']
    SERVICE_ACCOUNT_FILE = './milky-way-0-key.json'

    # prompts user for sign in creds
    # NOT IN USE
    #flow = InstalledAppFlow.from_client_secrets_file(SERVICE_ACCOUNT_FILE,SCOPES)
    #creds = flow.run_local_server(port=0)

    # get credentials from service account key
    creds = service_account.Credentials.from_service_account_file(SERVICE_ACCOUNT_FILE,scopes=SCOPES)
    service = build('calendar', 'v3' , credentials=creds)

    # define calendar id
    calID = os.environ['BETTERABI_GCAL_ID']

    # create the event
    event = {
            'summary': data['summary'] ,
            #'location':data['location'] ,
            #'description':data['description'],
            'start':{
                'dateTime':data['start_time'],
                'timeZone':'America/Los_Angeles',
                },
            'end':{
                'dateTime':data['end_time'],
                'timeZone':'America/Los_Angeles',
                },
            'reminders':{
                    'useDefault': True,
                    },
            }


    created_event = service.events().insert(calendarId=calID,body=event).execute()

    print(f"event created! Link: {created_event.get('htmlLink')}")

def build_payload(form):
# build next_month_form payload
    payload = {}
    inputs = form.find_all('input')
    for tag in inputs: # get names and values from inputs
        name = tag.get('name')
        value = tag.get('value')
        
        # if tag has name then add to payload
        if name:
            payload[name] = value
    return payload

def init_db():
    conn = sqlite3.connect('schedule.db')
    cursor = conn.cursor()
    cursor.execute('''
                   CREATE TABLE IF NOT EXISTS processed_events (
                       event_hash TEXT PRIMARY KEY,
                       month TEXT,
                       date TEXT,
                       event_name TEXT,
                       start_time TEXT,
                       end_time TEXT
                       )
                   ''')
    conn.commit()
    return conn

def is_new_event(cursor,event_hash):
    cursor.execute('SELECT 1 FROM processed_events WHERE event_hash = ?' , (event_hash,))
    return cursor.fetchone() is None

MONTHS = {
        'January':1,
        'February':2,
        'March':3,
        'April':4,
        'May':5,
        'June':6,
        'July':7,
        'August':8,
        'September':9,
        'October':10,
        'November':11,
        'December':12,
        }
# PST
def format_datetime(data):

    nums = data['time']
    if nums.endswith('pm'):
        # add 12 to hrs 
        hrs = int(nums.split(':')[0]) + 12
        mins = nums.split(':')[1].replace('pm','')
    else:
        hrs = nums.split(':')[0]
        mins = nums.split(':')[1].replace('am','')

    year = data['year']
    # make month enum
    month = MONTHS[data['month']]
    date = data['date'] 

    return f'{year}-{month}-{date}T{str(hrs)}:{mins}:00-08:00'
     
def get_calendar_events(soup,cursor,conn):

    # get month 
    month_yr = soup.find('span',class_='MonthTitle').get_text().split(' ')
    month = month_yr[0]
    yr = month_yr[1]

    # get days
    days = soup.find_all('td',{'class':'calendar_day_box'})

    days_organized = []
    for i in days:
        if i.find('div',class_='day_details') != None:

            # get information
            date = next(i.stripped_strings)
            details_div = i.find('div',class_='day_details')
            time = details_div.a.get_text(strip=True)

            # need to handle going over midnight (superbowl/world cup)
            start_time = ''.join(time.split(' ')[0:2])
            start_data = {
                    'year':yr,
                    'month':month,
                    'date':date,
                    'time':start_time
                    }
            fstart_time = format_datetime(start_data)

            end_time = ''.join(time.split(' ')[4:6])
            end_data = {
                    'year':yr,
                    'month':month,
                    'date':date,
                    'time':end_time
                    }
            fend_time = format_datetime(end_data)


            event = details_div.find('br').next_sibling.strip()


            # make hash
            unique_str = f"{month}-{date}-{start_time}-{end_time}-{event}"
            hash = hashlib.md5(unique_str.encode()).hexdigest()

            # add if new event 
            if is_new_event(cursor,hash):
                print('new event')

                event_payload = {
                        'summary':event,
                        'start_time':fstart_time,
                        'end_time':fend_time,
                        }

                try:
                    create_event(event_payload)
                except:
                    print('failure to create event')

                cursor.execute('''
                               INSERT INTO processed_events (event_hash,month,date,event_name,start_time,end_time)
                               VALUES (?,?,?,?,?,?)
                               ''',(hash,month,date,event,start_time,end_time))
                conn.commit()
            else:
                print('not new event')



url = "https://ess.abimm.com/ABIMM_ASP/Request.aspx"

# mimics a browser 
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    "Content-Type": "application/x-www-form-urlencoded",
        }
# cookie setting the Venue_Id
cookies= {
        "ABIMM_ESS_VenueId": os.environ['VENUE_ID'] ,
        }

# aspx.reqeuest style form 
form = {
        "APPNAME": "S21",
        "PRGNAME": "Login_Page",
        "arguments": "Venue_Id,Action",
        "Action": "Login",
        "Venue_Id": os.environ['VENUE_ID'],
        "AccessOverride": "<!$MG_AccessOverride>",
        "LoginId" : os.environ['BETTERABI_USER'],
        "PIN" : os.environ['BETTERABI_PASS'],
        "tz_offset_b": "8",
        "tz_offset_s": "<!$MG_SpecifiedTimeZone>",
        "req_couter_l": " 1",
        }

# sqlite conn
conn = init_db()
cursor = conn.cursor()

# login
session = requests.Session()
res = session.get(url,cookies=cookies,headers=headers,data=form)

# parse html
soup = bs(res.text,'html.parser')

# get session key
sk = soup.find('input',{'name':'SessionKey'})

eid = soup.find('input',{'name':'EmployeeId'})

# build goto_calendar_form paylaod
payload = {
    "appname": "S21",
    "prgname": "WebCalendar",
    "arguments": "EmployeeId,CurrentDate,CalendarType,Venue_Id",
    "Action": "ShowPage",
    "CalendarType": "B1",
    "EmployeeId": eid['value'],
    "SessionKey": sk['value'],
    "Venue_Id": os.environ['VENUE_ID']
}

# navigate to calendar
res = session.post(url,cookies=cookies,headers=headers,data=payload)

# parse html req 
soup = bs(res.text,'html.parser')

# get landing month
get_calendar_events(soup,cursor,conn)

# get next_month payload
form = soup.find('form',id='NextMonthForm')

# build payload 
payload = build_payload(form)

# go next month
res = session.post(url,cookies=cookies,headers=headers,data=payload)
soup = bs(res.text,'html.parser')

# get next month
get_calendar_events(soup,cursor,conn)




