package com.kevin999.likes.ui

/**
 * Human-readable labels for the backend's verification vocabulary.
 *
 * The backend distinguishes *where* a result came from (`provenance`) from
 * *how strong* the evidence behind it is (`evidenceKind`). The UI must never
 * collapse the two, and must never present a simulated run as a real one.
 */
object VerificationLabels {

    /** "real" is the only provenance that means an actual dispatch happened. */
    fun provenance(code: String): String = when (code.lowercase()) {
        "real" -> "Real"
        "sandbox" -> "Simulacion (sandbox)"
        "sample" -> "Datos de ejemplo"
        "cache" -> "Cache"
        "simulated" -> "Simulacion"
        "" -> "Desconocida"
        else -> code
    }

    /** True when the run touched a real provider rather than a simulation. */
    fun isRealProvenance(code: String): Boolean = code.equals("real", ignoreCase = true)

    /**
     * Evidence strength. "provider_ack" is the only value that can confirm a
     * delivery; anything else means the counter may have moved for a reason we
     * cannot attribute to this request.
     */
    fun evidence(code: String): String = when (code.lowercase()) {
        "provider_ack" -> "Acuse del proveedor"
        "signed" -> "Firma verificada"
        "caller_claim" -> "Solo referencia del llamador"
        "none", "" -> "Sin evidencia"
        else -> code
    }

    /** A one-line summary suitable for the result banner. */
    fun summary(provenanceCode: String, evidenceCode: String): String =
        "Procedencia: ${provenance(provenanceCode)} | Evidencia: ${evidence(evidenceCode)}"
}
