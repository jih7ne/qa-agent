# Parcel tracker API

For errors, only the status code matters, not the message.

## Track a parcel

GET /parcels/{number}

- Success: 200 with {"number": "1234567890", "status": "registered"}
- Errors: 400 or 404

## Register a parcel

POST /parcels with a JSON body: {"recipient": "Sara", "weight": 2.5}

- Success: 201 with {"number": "<new number>", "status": "registered"}
- Errors: 400

## Change the status of a parcel

PATCH /parcels/{number}/status with a JSON body: {"status": "in_transit"}

- Statuses: registered, in_transit, delivered, cancelled
- Success: 200 with {"number": "1234567890", "status": "in_transit"}
- Errors: 400, 404 or 409
