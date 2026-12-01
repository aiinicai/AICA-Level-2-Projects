package com.example.contacts

import com.example.data.ContactEntity
import java.util.Locale

/** Filters used when exporting the saved directory. Empty values mean no filter. */
data class ContactExportFilters(
    val company: String = "",
    val designation: String = "",
    val city: String = "",
)

object ContactSpreadsheetExporter {
    fun filterContacts(
        contacts: List<ContactEntity>,
        filters: ContactExportFilters,
    ): List<ContactEntity> = contacts.filter { contact ->
        containsIgnoreCase(contact.companyName, filters.company) &&
            containsIgnoreCase(contact.designation, filters.designation) &&
            containsIgnoreCase(contact.address, filters.city)
    }

    /**
     * Produces UTF-8 CSV with a BOM so Excel opens it with the correct character encoding.
     * The City filter is matched against the saved address because cards currently store the
     * complete business address rather than a separate city field.
     */
    fun toCsv(contacts: List<ContactEntity>): String = buildString {
        append('\uFEFF')
        appendLine(listOf("Name", "Phone numbers", "Email", "Designation", "Company", "Website", "Address", "Created").joinToString(",") { csv(it) })
        contacts.forEach { contact ->
            appendLine(
                listOf(
                    contact.name,
                    contact.mobileNumber.replace("\n", " | "),
                    contact.email,
                    contact.designation,
                    contact.companyName,
                    contact.companyWebsite,
                    contact.address,
                    contact.createdAt.toString(),
                ).joinToString(",") { csv(it) },
            )
        }
    }

    private fun containsIgnoreCase(value: String, query: String): Boolean =
        query.isBlank() || value.trim().lowercase(Locale.ROOT).contains(query.trim().lowercase(Locale.ROOT))

    private fun csv(value: String): String = "\"${value.replace("\"", "\"\"")}\""
}
