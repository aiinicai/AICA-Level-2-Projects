package com.ghabga.app.ui

/**
 * In-app Privacy Policy and Terms & Conditions. Bump [VERSION] when either changes materially:
 * every user is asked to review and accept again.
 *
 * Items in [square brackets] must be filled in by the publisher before release (legal entity, address, contact,
 * grievance officer, jurisdiction) and the text reviewed by a lawyer.
 */
object Legal {
    const val VERSION = 1
    const val UPDATED = "12 December 2026"
    private const val CONTACT = "[support email]"

    val privacy: List<Pair<String, String>> = listOf(
        "In short" to
            "Ghabga reads your transaction messages on your phone to track your money. Your data stays on your phone. " +
            "Ghabga has no servers, no internet permission, no ads and no analytics. We do not share or sell your information with anyone.",
        "Who we are" to
            "Ghabga (\"we\", \"us\") is published by [Developer / company legal name], [registered address], India. " +
            "Contact: $CONTACT. Grievance Officer: [name], [email].",
        "What Ghabga reads, and why" to
            "• SMS: only transactional messages from banks, cards, wallets, billers and travel providers, to record spends, income, bills and trips. " +
            "Personal conversations and one-time passwords (OTPs) are skipped. The original message text is kept only if you allow it, for as long as you choose.\n" +
            "• Notifications (optional, off by default): only from the food, grocery and shopping apps you allow (such as Swiggy, Zomato, Blinkit, Amazon, Flipkart, Meesho), " +
            "and only order details — store, items, amount and status — to show your ordering habits. Notifications from every other app are ignored and never stored.\n" +
            "• Contacts: only the contact you pick when splitting a bill. Ghabga does not read your address book.\n" +
            "• Camera and photos: only the invoices, receipts and profile photo you choose.\n" +
            "• Phone state (optional, for SIM binding): to notice when your SIM is removed or changed. Only salted, one-way fingerprints are kept — never your number or SIM serial.\n" +
            "• Fingerprint / face: handled entirely by Android. Ghabga only learns whether unlocking succeeded.",
        "Where your data is kept" to
            "In Ghabga's private storage on your phone, protected by Android's device encryption and your screen lock. " +
            "If you turn on backup, Ghabga encrypts everything with AES-256 using a password only you know, before saving it to your own Google Drive " +
            "(or iCloud in the iPhone version) or another place you pick. We can't read your backups and can't recover a forgotten backup password.",
        "Sharing" to
            "We do not sell, rent or share your personal data. Information leaves Ghabga only when you send it: a split request over WhatsApp or SMS, " +
            "a CSV export, or a backup. The service you choose handles it under its own privacy policy.",
        "Keeping and deleting data" to
            "You decide. Settings lets you limit how long message text is kept, clear it, delete imported data or delete everything. " +
            "Uninstalling Ghabga removes all data on the phone. Backups in your Drive stay until you delete them.",
        "Your rights" to
            "Under the Digital Personal Data Protection Act, 2023 and other laws in India, you can access, correct and erase your data, nominate someone, and raise a grievance. " +
            "Because your data is on your phone, you can do most of this yourself in Ghabga. For anything else, write to the Grievance Officer above. We will reply within the time the law requires.",
        "Children" to "Ghabga is meant for people aged 18 or over. A minor may use it only with a parent's or guardian's consent.",
        "Security" to
            "We use app-private storage, encrypted backups, optional app lock and SIM binding, and strict checks when restoring backups or reading shared codes. " +
            "No method is perfectly secure, so please keep your phone locked and your backup password safe.",
        "Changes" to "If this policy changes in a meaningful way, Ghabga will tell you in the app and ask you to accept it again.",
        "Contact" to "Questions or complaints: $CONTACT · Grievance Officer: [name], [email], [address].",
    )

    val terms: List<Pair<String, String>> = listOf(
        "Agreement" to "By using Ghabga you agree to these Terms and to the Privacy Policy. If you don't agree, please don't use the app.",
        "What Ghabga is" to
            "Ghabga is a personal money tracker. It shows information that it works out from your messages and entries. " +
            "It is not a bank or payment app, it never moves money, and nothing in it is financial, tax, legal or investment advice.",
        "Accuracy" to
            "Ghabga reads messages and invoices automatically, and it can misread or miss some. Check important figures — balances, card dues, " +
            "warranty dates, booking details — against your bank, card issuer, seller or travel provider before acting on them.",
        "Your responsibilities" to
            "Use Ghabga only for your own accounts and lawfully. Keep your phone, screen lock and backup password safe. " +
            "When you add friends to a split or share a split request, make sure they are happy to receive it. Don't misuse split codes or try to deceive others.",
        "Permissions" to "Ghabga asks for SMS, notifications, camera, phone-state and similar permissions only for the features described. You can withdraw any permission at any time in Android settings.",
        "Other services" to "Backups, sharing and order insights involve services like Google Drive, iCloud, WhatsApp, your SMS app and the shopping apps you allow. Their own terms apply to them.",
        "Price" to "Ghabga, including backup to your own Google Drive, is free. We may add, change or remove features.",
        "Our rights" to
            "The Ghabga name, logo, design and software belong to [Developer / company legal name]. You may use the app for personal, non-commercial purposes. " +
            "Please don't copy, modify, resell, or reverse-engineer it except where the law allows.",
        "No warranty" to "Ghabga is provided \"as is\" and \"as available\", without warranties of any kind, to the extent the law allows.",
        "Limitation of liability" to
            "To the extent the law allows, we are not liable for indirect or consequential loss, or for losses from relying on information in the app, " +
            "missed or misread messages, lost devices, or forgotten backup passwords.",
        "Ending use" to "You can stop using Ghabga at any time by deleting your data and uninstalling it.",
        "Law and disputes" to "These Terms are governed by the laws of India. Courts at [city], India have exclusive jurisdiction.",
        "Grievances" to "Contact the Grievance Officer: [name], [email], [address]. We will acknowledge and resolve complaints within the time the law requires.",
        "Changes" to "If these Terms change in a meaningful way, Ghabga will tell you in the app and ask you to accept them again.",
    )
}
