<template>
	<div class="mt-5 pt-5 border-t border-gray-200 space-y-3">
		<div class="flex items-center justify-between gap-4 flex-wrap">
			<p class="text-sm">
				Compte {{ label }} :
				<span
					class="font-medium"
					:class="connected ? 'text-green-700' : 'text-gray-500'"
				>
					{{ connected ? "connecté" : "non connecté" }}
				</span>
			</p>
			<div class="flex gap-2">
				<button
					v-if="connected"
					type="button"
					:class="SECONDARY_BUTTON_CLASS"
					@click="disconnect"
				>
					Déconnecter
				</button>
				<button
					type="button"
					:class="[BUTTON_CLASS, ACCENTS[accent].button]"
					@click="startLogin"
				>
					{{ connected ? "Reconnecter" : `Connecter ${label}` }}
				</button>
			</div>
		</div>

		<p v-if="warning" class="text-sm text-amber-700">{{ warning }}</p>
		<p v-if="hint && redirectUri" class="text-sm text-gray-500">
			{{ hint }} <code>{{ redirectUri }}</code>
		</p>

		<div v-if="loginStarted" class="space-y-2">
			<p class="text-sm text-gray-600">
				Autorise l'accès dans l'onglet {{ label }}. Tu arrives ensuite sur une
				page qui ne charge pas (<code>{{ redirectUri }}</code>), c'est normal :
				copie l'URL complète de la barre d'adresse et colle-la ici.
			</p>
			<div class="flex gap-2">
				<input
					v-model="redirectedUrl"
					type="text"
					:placeholder="redirectUri + '?code=...'"
					:class="[INPUT_CLASS, ACCENTS[accent].ring]"
					@keydown.enter.prevent="finishLogin"
				>
				<button
					type="button"
					:disabled="!redirectedUrl.trim()"
					:class="[BUTTON_CLASS, ACCENTS[accent].button]"
					@click="finishLogin"
				>
					Valider
				</button>
			</div>
		</div>

		<p
			v-if="message"
			class="text-sm"
			:class="messageOk ? 'text-emerald-600' : 'text-red-600'"
		>
			{{ message }}
		</p>
	</div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import {
	ACCENTS,
	BUTTON_CLASS,
	INPUT_CLASS,
	SECONDARY_BUTTON_CLASS,
	type Accent,
} from "~/utils/accents";
import { apiGet, apiPost } from "~/utils/api";

/** Connexion OAuth d'un compte (Spotify, SoundCloud) par copier-coller de l'URL de redirection */
const props = defineProps<{
	label: string;
	accent: Accent;
	/** Préfixe des routes : status, login-url, connect, disconnect */
	basePath: string;
	/** Texte affiché devant l'URI de redirection (à déclarer dans l'app du service) */
	hint?: string;
}>();

const connected = ref(false);
const canWrite = ref<boolean>();
const redirectUri = ref("");
const loginStarted = ref(false);
const redirectedUrl = ref("");
const message = ref("");
const messageOk = ref(true);

// Connexion faite avant l'ajout des droits de création de playlists
const warning = computed(() =>
	connected.value && canWrite.value === false
		? `Reconnecte ton compte ${props.label} pour autoriser la création de playlists (transferts).`
		: "",
);

async function fetchStatus() {
	try {
		const data = await apiGet<{
			connected: boolean;
			can_write?: boolean;
			redirect_uri: string;
		}>(`${props.basePath}/status`);
		connected.value = data.connected;
		canWrite.value = data.can_write;
		redirectUri.value = data.redirect_uri;
	} catch {
		// backend injoignable : on garde « non connecté »
	}
}

function setMessage(ok: boolean, text: string) {
	messageOk.value = ok;
	message.value = text;
}

function errorText(err: unknown): string {
	return err instanceof Error ? err.message : `Erreur de connexion ${props.label}`;
}

async function startLogin() {
	message.value = "";
	// Ouvert tout de suite (dans le clic) pour ne pas être bloqué comme popup
	const tab = window.open("", "_blank");
	try {
		const data = await apiGet<{ url: string; redirect_uri: string }>(
			`${props.basePath}/login-url`,
		);
		redirectUri.value = data.redirect_uri;
		if (tab) tab.location.href = data.url;
		else window.location.href = data.url;
		loginStarted.value = true;
	} catch (err: unknown) {
		tab?.close();
		setMessage(false, errorText(err));
	}
}

async function finishLogin() {
	try {
		await apiPost(`${props.basePath}/connect`, {
			code: redirectedUrl.value.trim(),
		});
		setMessage(true, `Compte ${props.label} connecté`);
		loginStarted.value = false;
		redirectedUrl.value = "";
		await fetchStatus();
	} catch (err: unknown) {
		setMessage(false, errorText(err));
	}
}

async function disconnect() {
	try {
		await apiPost(`${props.basePath}/disconnect`);
		setMessage(true, `Compte ${props.label} déconnecté`);
	} catch (err: unknown) {
		setMessage(false, errorText(err));
	}
	await fetchStatus();
}

onMounted(fetchStatus);
</script>
