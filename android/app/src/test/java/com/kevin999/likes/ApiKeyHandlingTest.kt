package com.kevin999.likes

import com.kevin999.likes.data.ApiKeyValidator
import com.kevin999.likes.data.InMemoryApiKeyStore
import com.kevin999.likes.ui.LikesViewModel
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Tests for the runtime API key handling: validation, secure storage semantics,
 * missing-key behaviour and that the raw secret never reaches the UI state.
 */
class ApiKeyHandlingTest {

    private val validKey = "k999_abcd_" + "s".repeat(43)

    // ---------------------------------------------------------------- validator
    @Test
    fun `valid key passes validation`() {
        assertNull(ApiKeyValidator.reason(validKey))
        assertTrue(ApiKeyValidator.isValid(validKey))
    }

    @Test
    fun `empty key is rejected`() {
        assertEquals("Introduce la clave de API del backend.", ApiKeyValidator.reason(""))
        assertFalse(ApiKeyValidator.isValid(null))
        assertFalse(ApiKeyValidator.isValid("   "))
    }

    @Test
    fun `wrong prefix is rejected`() {
        val reason = ApiKeyValidator.reason("apikey_abcd_" + "s".repeat(43))
        assertNotNull(reason)
        assertTrue(reason!!.contains("k999_"))
    }

    @Test
    fun `key with too few parts is rejected`() {
        assertNotNull(ApiKeyValidator.reason("k999_abcd"))
    }

    @Test
    fun `short secret part is rejected`() {
        assertNotNull(ApiKeyValidator.reason("k999_abcd_short"))
    }

    @Test
    fun `validation message never contains the key`() {
        val badKey = "not-a-valid-key-at-all-xyz"
        val reason = ApiKeyValidator.reason(badKey)
        assertNotNull(reason)
        assertFalse(reason!!.contains(badKey))
    }

    @Test
    fun `mask hides the secret part`() {
        val masked = ApiKeyValidator.mask(validKey)
        assertTrue(masked.startsWith("k999_abcd_"))
        assertFalse(masked.contains("s".repeat(43)))
        assertTrue(masked.contains("*"))
    }

    @Test
    fun `mask of empty key is empty`() {
        assertEquals("", ApiKeyValidator.mask(null))
        assertEquals("", ApiKeyValidator.mask(""))
    }

    // ------------------------------------------------------------------- store
    @Test
    fun `store round trip`() {
        val store = InMemoryApiKeyStore()
        assertNull(store.load())
        store.save(validKey)
        assertEquals(validKey, store.load())
    }

    @Test
    fun `saving blank clears the key`() {
        val store = InMemoryApiKeyStore(validKey)
        store.save("   ")
        assertNull(store.load())
    }

    @Test
    fun `clear removes the key`() {
        val store = InMemoryApiKeyStore(validKey)
        store.clear()
        assertNull(store.load())
    }

    @Test
    fun `store trims surrounding whitespace`() {
        val store = InMemoryApiKeyStore()
        store.save("  $validKey  ")
        assertEquals(validKey, store.load())
    }

    // --------------------------------------------------------------- view model
    @Test
    fun `view model starts without a key`() {
        val vm = LikesViewModel(InMemoryApiKeyStore())
        assertFalse(vm.state.value.hasApiKey)
        assertEquals("", vm.state.value.apiKeyMasked)
    }

    @Test
    fun `submitting a valid key marks it configured`() {
        val vm = LikesViewModel(InMemoryApiKeyStore())
        assertTrue(vm.onApiKeySubmit(validKey))
        assertTrue(vm.state.value.hasApiKey)
        assertTrue(vm.state.value.apiKeyMasked.startsWith("k999_abcd_"))
    }

    @Test
    fun `raw key is never stored in ui state`() {
        val vm = LikesViewModel(InMemoryApiKeyStore())
        vm.onApiKeySubmit(validKey)
        val state = vm.state.value
        // Nothing in the rendered state may contain the secret part.
        assertFalse(state.apiKeyMasked.contains("s".repeat(43)))
        assertFalse(state.lastMessage?.contains("s".repeat(43)) == true)
        assertFalse(state.apiKeyMasked == validKey)
    }

    @Test
    fun `invalid key is rejected and not stored`() {
        val store = InMemoryApiKeyStore()
        val vm = LikesViewModel(store)
        assertFalse(vm.onApiKeySubmit("garbage"))
        assertFalse(vm.state.value.hasApiKey)
        assertNull(store.load())
        assertTrue(vm.state.value.lastMessageIsError)
    }

    @Test
    fun `clearing the key updates state`() {
        val store = InMemoryApiKeyStore(validKey)
        val vm = LikesViewModel(store)
        assertTrue(vm.state.value.hasApiKey)
        vm.onApiKeyClear()
        assertFalse(vm.state.value.hasApiKey)
        assertNull(store.load())
    }

    @Test
    fun `submit without a key is blocked before any network call`() {
        val vm = LikesViewModel(InMemoryApiKeyStore())
        vm.onUidChange("123456789")
        vm.submit()
        val state = vm.state.value
        assertTrue(state.lastMessageIsError)
        assertTrue(state.lastMessage!!.contains("clave de API"))
        // No history was fetched, so nothing could have been sent.
        assertTrue(state.history.isEmpty())
    }
}
