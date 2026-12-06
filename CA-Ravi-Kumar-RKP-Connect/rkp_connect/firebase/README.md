# Firebase rules for RKP Connect (project rkp-connect)

- firestore.rules: Firestore > Rules. Keeps the office rules already live and adds the
  phone-OTP client model (spec section 13): only a phone-verified user creates a request,
  only with appUserId == their uid; clients read only their own requests, approved replies,
  notifications and app_users doc; clients can never write portalEligible, clientRecordId,
  userState or a request status (status must be 'new' on create).
- storage.rules: Storage > Rules. Attachments go to query_attachments/{uid}/{requestId}_{file}.

Publish: paste each file into the Firebase console Rules editor and press Publish,
or run `firebase deploy --only firestore:rules,storage`.
