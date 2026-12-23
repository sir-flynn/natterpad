"""Numbers that look like times and are not. Every sentence must stay as it was heard."""

REPORTED = """
Change the PIN from 0915 to 1230.
Enter the code at 0915.
Block ports 0800 to 0900.
Open ports from 1000 to 2000 today.
Set the mode from 0644 to 0755.
Delete rows 0100 to 0200, please.
Upgrade from 3.10 to 3.12 today.
Sell at 18.49 tomorrow.
Set the limit order at 12.50 today.
Transfer from 1000 to 1200 tomorrow.
Raise the limit from 1000 to 1500 today.
Set the dose at 0.25 tonight.
The blood sugar was at 5.45 this morning.
Change the mode from 0644 to 0600
Apply migrations until 0012
The code is 0915 to 1200
Upgrade from 09.04 to 10.04
Raise the limit from 1000 to 1200 tomorrow
Delete the lines from 1000 to 1200 tomorrow
Upgrade Ubuntu from 20.04 to 22.04 on Monday
Pin Node at 20.10 today
Look at 1849 tomorrow
Fix the bug at 1849 today
Transfer by 1500 today
Sell at 1500 tomorrow
The queue was at 1500 yesterday
By 2030 on Monday we expect growth
The lesson covers from 1939 to 1945 today
Until 1950 daily life was hard
Train the model at 1200
The meeting ID is at 1234
The event bus is at 1200 and rising
Set the alarm limit at 1500
Change the oil at 1200 hours
Room 215 am I right?
The dose was 200 p.m.
Yesterday from 1000 to 1200, sales doubled
we meet tomorrow at 1849 Market Street
"""

CODING = """
Set a breakpoint at 1230 in the parser.
The error is at 1849 in main.py.
Kill the process at 1420 today.
Jump to line 1015 tomorrow.
The server listens at 1234 today.
Scale the pods from 1000 to 1200 on Friday.
The build number went from 1015 to 1020 today.
Pin Python at 3.12 tomorrow.
We run version 10.15 until Friday.
Bump it from 1.30 to 1.45 this morning.
Set the timeout at 1500 today.
Cap the tokens at 2000 tonight.
Batch size at 1024, learning rate later.
The train loss was at 1230 on Monday.
Train at 1200 steps a second.
Train it from 1000 to 1200 today.
The training run stopped at 1300 today.
Start the counter at 0100 please.
Offsets 0000 to 0030 are reserved.
Read from 0200 until 0400 today.
Port 1433 to 1434, both closed.
Open port 2222 at 1200 today.
The IDs run from 1100 to 1159 today.
Give the file mode 0600 tomorrow.
Change it from 0700 to 0750 on Monday.
Commit 1230 was yesterday.
Issue 1849 on Monday was closed.
Merge pull request 1015 today.
The latency was at 1200 this morning and rising.
Memory is at 1530 today.
The cache holds from 1000 to 1500 entries.
Flight mode at 1200 crashes the app.
The bus address is at 1230.
The call stack is at 1200 today.
Meeting room API v10.30 is out.
The reminder table is at 1200 rows.
Remind me at line 1200 to stop.
See RFC 1149 from Monday.
Rate limit at 1200, then retry.
The clock speed is at 1849 today.
"""

MONEY = """
The price is at 1849 today.
Buy at 12.50 on Monday.
Shares opened at 10.15 on Tuesday.
The stock closed at 18.49 yesterday.
Pay 1200 by Friday.
Pay by 1200 today, not 1500.
Budget from 1000 to 1500 tomorrow.
The invoice is for 1849 on Thursday.
We sold 1200 until yesterday.
Lunch was at 12.50 a head.
Lunch at 12.50 is too dear.
Dinner at 18.49 each.
Train tickets at 18.49 are cheap.
The train fare is at 10.50 today.
The flight costs from 1000 to 1200 tomorrow.
Flight prices start at 1200.
Bid from 1500 to 1800 tonight.
The meeting budget is at 1500.
Interest went from 1.15 to 1.45 today.
Gold is at 2015 today.
The pound was at 1.30 on Monday.
Set the rate at 0.45 from Monday.
Raise it by 1200 tomorrow.
Rent is due, 1230, on Friday.
Bitcoin fell from 2030 to 2015 today.
The balance was 1430 yesterday.
I owe you 10.30 from Tuesday.
The insurance covers up to 2000 on Monday.
Order 1200 tomorrow.
Call options at 1200 expire today.
"""

HEALTH = """
Take 200 pm.
Take it before 200 pm tablets run out.
Take 500 am and 200 pm.
Take 250 p.m. with food.
Give him 0.30 tonight.
The dose is 100 am and 150 pm.
Insulin from 10.15 to 12.30 today.
Her blood sugar went from 5.30 to 7.45 this morning.
The heart rate test stopped at 1200 yesterday.
Calories were at 1849 today.
I ate 1500 yesterday.
Keep it under 2000 until Sunday.
Steps are at 1230 this evening.
Weight went from 10.15 to 10.05 on Monday.
Take 1000 until Friday.
The scan was at 1500 volts.
Bed 1204 am I in?
The count was at 1100 on Tuesday.
He slept 1200 hours this year.
The appointment number is at 1234.
Appointment 1015 was yesterday.
The appointment letter is at 1200 words.
The lamp lasts until 1200 hours.
After 1200 hours, replace the filter.
From 1000 to 1200 hours of sun.
At 1500 hours the pump needs oil.
"""

ADDRESSES = """
He lives at 1849 Market Street.
She moves in tomorrow at 1230 Oak Road.
On Monday at 1015 Hill Lane we view a flat.
The meeting is at 1849 Market Street.
Meet me at 1200 High Street.
Meet us at 1430 Park Avenue tomorrow.
Lunch at 1015 King Street.
See you at 1204 Station Road.
The interview is at 1100 Broadway.
Flat 1204 from Monday.
Room 1015 am I in the right place?
Room 1830 is free tomorrow.
Gate 1130 is closed today.
The bus stop is at 1234.
Bus 1230 from Monday runs later.
Flight 1849 is late today.
Flight 1015 at gate 1200 is boarding.
Train 1430 is cancelled today.
Call me on 0800 1234.
Call 0800 1111 tomorrow.
Call me at 0800 123 456.
Dial 1230 from Monday.
Extension 1015 until Friday.
The postcode is 1010 from today.
Locker 0915 to 0920 are taken.
Today at 1600 Pennsylvania Avenue there was a party.
The plane is at 1200 feet.
The flight is at 1200 feet and climbing.
The lines meet at 1200.
The roads meet at 1430 metres.
"""

HISTORY = """
In 1849 the train was slow.
Since 1849 the prices have gone up.
From 1914 to 1918 there was a war.
From 1939 to 1945, today's Europe was made.
The meeting of 1945 changed the world.
The meetings from 1919 to 1920 failed.
The meeting from 1939 to 1945 never ended.
Before 1950 on a Monday, shops were shut.
After 1945 today's borders were drawn.
Until 2030 on current trends, it grows.
By 2030 today's children are adults.
On the 3rd of March 1849 it snowed.
March 3, 1849, was a Saturday.
The plan runs from Monday until 2030.
From tomorrow until 2030 it is free.
Valid from 1 March 2026 until 2030.
The film from 1950 is on tonight.
The class of 2015 meets on Friday.
Born in 1920, he died in 2010.
The 1230 charter was read on Sunday.
Rome in 1200 and Paris in 1300.
The 2012 games began on Friday.
A flight in 1919 took all day.
Around 1200 the castle was built.
Between 1000 and 1200 people lived there.
"""

OTHER = """
About 1200 people came yesterday.
On Monday at 1200 people had voted.
Tomorrow at 1500 metres it will snow.
Yesterday at 1200 dollars it was sold.
There were 1015 on Friday.
We walked from 1000 to 1500 today.
The score is 10.15 tonight.
I got to level 1200 today.
Page 1230 is for tomorrow.
Chapter 10.30 am I right?
The oven is at 2000 today.
The meeting has 1200 people tomorrow.
The meeting for 1200 people is off.
Remind me about 1200 tomorrow.
Remind me to order 1500 on Friday.
Look at 215 am I right?
Count from 1000 to 1200 tomorrow.
Stop at 1200 and count again.
It ends at 1849.
It was at 1849.
"""

NUMBERS = CODING + MONEY + HEALTH + ADDRESSES + HISTORY + OTHER


def lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line]
