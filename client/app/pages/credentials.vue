<template>
	<form class="space-y-6 max-w-3xl" @submit.prevent="save">
		<div>
			<h2 class="text-xl font-semibold">Réglages</h2>
			<p class="text-sm text-gray-500">
				Clés d'API utilisées pour lister, télécharger et transférer tes
				playlists. YouTube ne demande aucune configuration.
			</p>
		</div>

		<SectionCard
			v-for="service in SERVICES"
			:key="service.id"
			:title="service.title"
		>
			<template #actions>
				<a
					:href="service.help"
					target="_blank"
					rel="noopener"
					class="text-sm"
					:class="ACCENTS[service.accent].link"
				>
					Créer une application ↗
				</a>
			</template>

			<div class="grid sm:grid-cols-2 gap-4">
				<label
					v-for="field in service.fields"
					:key="field.key"
					class="block text-sm"
					:class="{ 'sm:col-span-2': 'wide' in field }"
				>
					<span class="block mb-1 font-medium text-gray-700">
						{{ field.label }}
					</span>
					<input
						v-model="form[field.key]"
						type="text"
						autocomplete="off"
						:class="[INPUT_CLASS, ACCENTS[service.accent].ring]"
					>
				</label>
			</div>

			<!-- Connexion du compte (OAuth) : lecture des playlists, création lors des transferts -->
			<AccountConnect
				:label="service.title"
				:accent="service.accent"
				:base-path="service.authPath"
				:hint="service.authHint"
			/>
		</SectionCard>

		<div class="flex items-center gap-4">
			<button
				type="submit"
				:disabled="isSaving"
				:class="[BUTTON_CLASS, 'bg-gray-900 hover:bg-gray-700']"
			>
				<LoadingSpinner v-if="isSaving" class="w-4 h-4" />
				Enregistrer
			</button>
			<p
				v-if="saveMessage"
				class="text-sm"
				:class="saveOk ? 'text-emerald-600' : 'text-red-600'"
			>
				{{ saveMessage }}
			</p>
		</div>
	</form>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { ACCENTS, BUTTON_CLASS, INPUT_CLASS } from "~/utils/accents";
import { apiGet, apiPost } from "~/utils/api";

type CredentialKey =
	| "soundcloud_client_id"
	| "soundcloud_client_secret"
	| "soundcloud_user_id"
	| "spotify_client_id"
	| "spotify_client_secret"
	| "spotify_user_id";

const SERVICES = [
	{
		id: "soundcloud",
		title: "SoundCloud",
		accent: "orange",
		help: "https://soundcloud.com/you/apps",
		authPath: "/api/sc_auth_infos",
		authHint: "Nécessaire seulement pour transférer vers SoundCloud. URI de redirection à déclarer dans l'app SoundCloud :",
		fields: [
			{ key: "soundcloud_client_id", label: "Client ID" },
			{ key: "soundcloud_client_secret", label: "Client secret" },
			{ key: "soundcloud_user_id", label: "User ID", wide: true },
		],
	},
	{
		id: "spotify",
		title: "Spotify",
		accent: "green",
		help: "https://developer.spotify.com/dashboard",
		authPath: "/api/sp_auth_infos",
		authHint: "URI de redirection à déclarer dans l'app Spotify :",
		fields: [
			{ key: "spotify_client_id", label: "Client ID" },
			{ key: "spotify_client_secret", label: "Client secret" },
			{ key: "spotify_user_id", label: "User ID (optionnel)", wide: true },
		],
	},
] as const satisfies readonly {
	id: string;
	title: string;
	accent: keyof typeof ACCENTS;
	help: string;
	authPath: string;
	authHint: string;
	fields: readonly { key: CredentialKey; label: string; wide?: boolean }[];
}[];

const form = ref<Record<CredentialKey, string>>({
	soundcloud_client_id: "",
	soundcloud_client_secret: "",
	soundcloud_user_id: "",
	spotify_client_id: "",
	spotify_client_secret: "",
	spotify_user_id: "",
});

// Enregistrement
const isSaving = ref(false);
const saveMessage = ref("");
const saveOk = ref(true);

async function save() {
	if (!form.value.soundcloud_client_id && !form.value.spotify_client_id) {
		saveOk.value = false;
		saveMessage.value = "Renseigne au moins les clés SoundCloud ou Spotify";
		return;
	}
	isSaving.value = true;
	try {
		await apiPost("/api/credentials/create-or-update", {}, form.value);
		saveOk.value = true;
		saveMessage.value = "Enregistré";
	} catch (err: unknown) {
		saveOk.value = false;
		saveMessage.value =
			err instanceof Error ? err.message : "Erreur lors de l'enregistrement";
	} finally {
		isSaving.value = false;
	}
}

onMounted(async () => {
	try {
		const data = await apiGet<Partial<Record<CredentialKey, string | number | null>> | null>(
			"/api/credentials/",
		);
		if (data) {
			for (const key of Object.keys(form.value) as CredentialKey[]) {
				form.value[key] = data[key]?.toString() ?? "";
			}
		}
	} catch {
		// pas encore de credentials enregistrés
	}
});
</script>
