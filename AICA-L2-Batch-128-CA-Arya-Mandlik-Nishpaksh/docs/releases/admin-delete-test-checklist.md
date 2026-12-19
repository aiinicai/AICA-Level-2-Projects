# Admin delete — test checklist

Deletes are permanent, and the live database holds the demo data for the video. So these steps
delete only a test person and a test engagement made for the purpose. Sign in as **Neha Joshi
(Admin)** from the sign-in screen.

## Deleting a person

1. Users & Roles → **Add user**: name "Test Person", email `test.person@sahyadriledger.example`,
   role Staff → **Add and send declaration**.
2. On Test Person's row, click the **bin icon**. The dialog lists what goes with them (1 declaration
   request, 0 holdings…). Click **Delete permanently**. A green message says "Test Person was deleted."
   and the row is gone.
3. Click the bin icon on **Vikram Deshpande**: the dialog says he cannot be deleted (Managing Partner,
   Engagement Partner on …) and **Delete permanently** stays grey. Close it.
4. Click the bin icon on **Meera Kulkarni**: refused (Risk Partner). Close it.
5. Your own row (Neha) has no bin icon.
6. Settings → Audit log: the deletions of Test Person's records are listed.

## Deleting an engagement

1. Open any engagement → **Roll forward to next year** → **Roll forward**. A new draft engagement
   opens (note its code, e.g. ENG-0170).
2. On that new engagement click **Delete engagement**. The dialog lists the team, requests,
   declarations and conflicts that go with it.
3. **Delete permanently** stays grey until you type the code exactly. Type it, click
   **Delete permanently**. You land on the Engagements list with "ENG-0170 was deleted."
4. The engagement you rolled forward from is unchanged.
5. Sign in as **Sameer Patwardhan (Manager)** and open an engagement: there is no Delete button.
   Users & Roles is not in his menu.

## Deleting a client

1. Clients & Engagements → Clients → **Add client**: name "Test Client Pvt Ltd", any PAN and CIN
   not already used, unlisted → save.
2. Open Test Client Pvt Ltd → **New engagement**, create a small engagement for it (any type,
   Engagement Partner Anjali Gokhale) so there is something to go with the client.
3. Back on the client page click **Delete client**. The dialog lists 1 engagement (its code), its
   declarations and conflicts.
4. **Delete permanently** stays grey until you type "Test Client Pvt Ltd". Type it and delete. You
   land on the Clients list with "Test Client Pvt Ltd was deleted.", and its engagement is gone from
   the Engagements list.
5. Sign in as **Vikram Deshpande (Managing Partner)** and open any client: there is no Delete
   button.
