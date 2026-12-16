<template>
	<div class="space-y-6">
		<SectionCard
			title="Transférer une playlist"
			description="Chaque titre est recherché sur l'autre service ; la nouvelle playlist est créée en privé sur ton compte. Les titres introuvables sont listés."
		>
			<div class="space-y-4">
				<div
					class="inline-flex p-1 gap-1 bg-gray-100 rounded-lg text-sm font-medium"
					role="radiogroup"
				>
					<button
						v-for="d in DIRECTIONS"
						:key="d.source"
						type="button"
						role="radio"
						:aria-checked="source === d.source"
						class="px-3 py-1.5 rounded-md transition-colors"
						:class="
							source === d.source
								? 'bg-white text-gray-900 shadow-sm'
								: 'text-gray-600 hover:text-gray-900'
						"
						@click="source = d.source"
					>
						{{ d.label }}
					</button>
				</div>

				<form class="flex gap-2" @submit.prevent="start">
					<select
						v-model="playlistId"
						:disabled="loadingPlaylists || playlists.length === 0"
						:class="[INPUT_CLASS, ACCENTS.violet.ring]"
					>
						<option value="" disabled>
							{{
								loadingPlaylists
									? "Chargement des playlists…"
									: playlists.length
										? "Choisis une playlist"
										: "Aucune playlist"
							}}
						</option>
						<option v-for="p in playlists" :key="p.id" :value="p.id">
							{{ p.name }} ({{ p.track_count }} titres)
						</option>
					</select>
					<button
						type="submit"
						:disabled="isStarting || !playlistId"
						:class="[BUTTON_CLASS, ACCENTS.violet.button]"
					>
						<LoadingSpinner v-if="isStarting" class="w-4 h-4" />
						Transférer
					</button>
				</form>

				<p v-if="playlistsError" class="text-sm text-red-600">
					{{ playlistsError }}
					<NuxtLink to="/credentials" class="ml-1 underline">Réglages</NuxtLink>
				</p>
				<p v-if="startError" class="text-sm text-red-600">
					{{ startError }}
					<NuxtLink to="/credentials" class="ml-1 underline">Réglages</NuxtLink>
				</p>
				<p class="text-xs text-gray-500">
					{{ currentDirection.note }}
				</p>
			</div>
		</SectionCard>

		<SectionCard
			title="Transferts récents"
			:description="transfers.length ? undefined : 'Aucun transfert pour l\'instant'"
			flush
		>
			<ul v-if="transfers.length" class="divide-y divide-gray-100">
				<li v-for="t in transfers" :key="t.id" class="px-5 py-3 space-y-2">
					<div class="flex items-start justify-between gap-4">
						<div class="min-w-0">
							<p class="font-medium truncate">
								{{ t.source_name || "Lecture de la playlist…" }}
							</p>
							<p class="text-sm text-gray-500">
								{{ SERVICE_LABELS[t.source] }} → {{ SERVICE_LABELS[t.target] }}
								· {{ formatDate(t.created_at) }}
							</p>
						</div>
						<a
							v-if="t.status === 'done' && t.target_url"
							:href="t.target_url"
							target="_blank"
							rel="noopener"
							:class="[SECONDARY_BUTTON_CLASS, 'shrink-0']"
						>
							Ouvrir la playlist ↗
						</a>
						<span
							v-else
							class="shrink-0 text-xs font-medium px-2 py-1 rounded-full"
							:class="STATUS_STYLES[t.status]"
						>
							{{ STATUS_LABELS[t.status] }}
						</span>
					</div>

					<div v-if="isActive(t)" class="space-y-1">
						<div class="h-1.5 bg-gray-100 rounded-full overflow-hidden">
							<div
								class="h-full bg-violet-500 transition-all"
								:style="{ width: `${progress(t)}%` }"
							/>
						</div>
						<p class="text-xs text-gray-500">
							{{
								t.total
									? `${t.processed}/${t.total} titres analysés · ${t.matched} trouvés`
									: "Lecture de la playlist…"
							}}
						</p>
					</div>

					<p
						v-if="t.message"
						class="text-sm"
						:class="t.status === 'error' ? 'text-red-600' : 'text-emerald-600'"
					>
						{{ t.message }}
					</p>

					<details v-if="!isActive(t) && t.unmatched.length" class="text-sm">
						<summary class="cursor-pointer text-gray-600 hover:text-gray-900">
							{{ t.unmatched.length }} titre{{ t.unmatched.length > 1 ? "s" : "" }}
							introuvable{{ t.unmatched.length > 1 ? "s" : "" }}
						</summary>
						<ul class="mt-2 pl-4 space-y-0.5 text-gray-600 list-disc">
							<li v-for="(u, i) in t.unmatched" :key="i">
								<span v-if="u.artist">{{ u.artist }} — </span>{{ u.title }}
							</li>
						</ul>
					</details>
				</li>
			</ul>
		</SectionCard>
	</div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import {
	ACCENTS,
	BUTTON_CLASS,
	INPUT_CLASS,
	SECONDARY_BUTTON_CLASS,
} from "~/utils/accents";
import { apiGet, apiPost } from "~/utils/api";

type Service = "spotify" | "soundcloud";
type TransferStatus = "pending" | "running" | "done" | "error";

interface SourcePlaylist {
	id: string;
	name: string;
	url: string;
	track_count: number;
}

interface Transfer {
	id: number;
	source: Service;
	target: Service;
	source_name: string;
	source_url: string;
	target_url: string;
	status: TransferStatus;
	message: string;
	total: number;
	processed: number;
	matched: number;
	unmatched: { artist: string; title: string }[];
	created_at: string;
}

const SERVICE_LABELS: Record<Service, string> = {
	spotify: "Spotify",
	soundcloud: "SoundCloud",
};

const DIRECTIONS = [
	{
		source: "spotify",
		label: "Spotify → SoundCloud",
		note: "Seules les playlists dont tu es propriétaire (ou collaborateur) sont proposées : Spotify ne donne pas le contenu des autres. Nécessite le compte SoundCloud connecté dans Réglages.",
	},
	{
		source: "soundcloud",
		label: "SoundCloud → Spotify",
		note: "Si ton compte SoundCloud n'est pas connecté dans Réglages, seules tes playlists publiques sont proposées.",
	},
] as const satisfies readonly { source: Service; label: string; note: string }[];

const STATUS_LABELS: Record<TransferStatus, string> = {
	pending: "En attente",
	running: "En cours",
	done: "Terminé",
	error: "Échec",
};

const STATUS_STYLES: Record<TransferStatus, string> = {
	pending: "bg-gray-100 text-gray-600",
	running: "bg-violet-100 text-violet-700",
	done: "bg-emerald-100 text-emerald-700",
	error: "bg-red-100 text-red-700",
};

// Choix de la playlist source
const source = ref<Service>("spotify");
const currentDirection = computed(
	() => DIRECTIONS.find((d) => d.source === source.value)!,
);
const playlists = ref<SourcePlaylist[]>([]);
const playlistId = ref("");
const loadingPlaylists = ref(false);
const playlistsError = ref("");
// Évite qu'une réponse lente de l'ancien service écrase la liste du nouveau
let playlistsRequest = 0;

async function fetchPlaylists() {
	const request = ++playlistsRequest;
	loadingPlaylists.value = true;
	playlistsError.value = "";
	playlists.value = [];
	playlistId.value = "";
	try {
		const data = await apiGet<SourcePlaylist[]>(
			`/api/transfer/playlists?service=${source.value}`,
		);
		if (request !== playlistsRequest) return;
		playlists.value = data.sort((a, b) =>
			a.name.localeCompare(b.name, "fr", { sensitivity: "base" }),
		);
	} catch (err: unknown) {
		if (request !== playlistsRequest) return;
		playlistsError.value =
			err instanceof Error ? err.message : "Erreur de chargement des playlists";
	} finally {
		if (request === playlistsRequest) loadingPlaylists.value = false;
	}
}

watch(source, () => {
	startError.value = "";
	fetchPlaylists();
});

// Lancement
const isStarting = ref(false);
const startError = ref("");

async function start() {
	isStarting.value = true;
	startError.value = "";
	try {
		const transfer = await apiPost<Transfer>("/api/transfer/start", {
			source: source.value,
			playlist_id: playlistId.value,
		});
		transfers.value = [transfer, ...transfers.value.filter((t) => t.id !== transfer.id)];
		playlistId.value = "";
		schedulePoll();
	} catch (err: unknown) {
		startError.value =
			err instanceof Error ? err.message : "Erreur au lancement du transfert";
	} finally {
		isStarting.value = false;
	}
}

// Suivi : rafraîchi toutes les 2 s tant qu'un transfert tourne
const transfers = ref<Transfer[]>([]);
let pollTimer: ReturnType<typeof setTimeout> | undefined;

function isActive(t: Transfer): boolean {
	return t.status === "pending" || t.status === "running";
}

function progress(t: Transfer): number {
	return t.total ? Math.round((t.processed / t.total) * 100) : 0;
}

async function fetchTransfers() {
	try {
		transfers.value = await apiGet<Transfer[]>("/api/transfer/");
	} catch {
		// on réessaiera au prochain passage
	}
}

function schedulePoll() {
	clearTimeout(pollTimer);
	pollTimer = setTimeout(async () => {
		await fetchTransfers();
		if (transfers.value.some(isActive)) schedulePoll();
	}, 2000);
}

function formatDate(value: string): string {
	const date = new Date(value);
	return Number.isNaN(date.getTime())
		? value
		: date.toLocaleString("fr-FR", {
				day: "numeric",
				month: "short",
				hour: "2-digit",
				minute: "2-digit",
			});
}

onMounted(async () => {
	fetchPlaylists();
	await fetchTransfers();
	if (transfers.value.some(isActive)) schedulePoll();
});

onUnmounted(() => clearTimeout(pollTimer));
</script>
