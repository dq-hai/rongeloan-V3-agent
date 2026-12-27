from reports import reminders,period
from datetime import date
day=date(2026,12,1)
alarms=reminders([dict(id="a",late=1,due="2026-11-30"),dict(id="b",due="2026-12-08"),
    dict(id="c",due="2026-12-09"),dict(id="d",next_contact="2026-12-01"),
    dict(id="e",promised_on="2026-11-30")],day)
assert [a["id"] for a in alarms]==["a","b","d","e"]
assert reminders([],day)==[]
item=dict(id="repeat",late=2,next_contact=str(day))
first=reminders([item,item],day)
assert len(first)==1 and first==reminders([item],day) and "跟进到期" in first[0]["reason"]
assert first[0]["draft"] and reminders([dict(id="repeat",due="2027-01-01")],day)==[]
print("Alerts, overdue, boundary, follow-up, promise and empty recovery OK")
i=(day-date(1970,1,1)).days
r=dict(today=str(day),days=[dict(dayIndex=i,quantity=2,volume="0.10"),dict(dayIndex=i-1,quantity=1,volume="0.20")])
assert period(r,'月报')[0]['区间申请金额']=='0.10'
assert period(r,'周报')[0]['区间申请金额']=='0.30'
assert len(period(r,'趋势')[1])==7
assert period(r,'日报')[0]['区间申请笔数']==2
assert period(dict(today=str(day),days=[]),'周报')[0]['区间申请金额']=='0.00'
print('Daily, Monday-based weekly, calendar month, zero days and decimal precision OK')
