#!/usr/bin/env python3
"""Autotune com memoria para o Turnip (Mesa).

O autotune "profiled" do Turnip mede, para cada render pass, se desenhar em
GMEM (memoria interna da GPU) ou SYSMEM e mais rapido. Hoje ele esquece tudo
quando o jogo fecha (e tambem quando descarta historicos antigos durante o jogo),
e precisa explorar de novo, rodando parte das vezes no modo mais lento.

Este patch:
  1. Cria uma chave "estavel" por render pass (sem enderecos de memoria da GPU,
     que mudam a cada execucao).
  2. Guarda num arquivo por jogo qual modo venceu para cada chave estavel.
  3. Ao ver um render pass de novo (mesma sessao ou sessao seguinte), comeca
     direto no modo vencedor (99% / 1%) em vez de 50/50, e continua medindo:
     se a medicao discordar, ele corrige sozinho.
  4. Liga TU_AUTOTUNE_ALGO=profiled por padrao (se ninguem definir outro).

Variaveis de ambiente:
  TU_AUTOTUNE_MEMORY=0          desliga a memoria
  TU_AUTOTUNE_CACHE_DIR=/pasta  onde salvar (senao tenta varias pastas)

Uso: autotune_memory.py <pasta-do-mesa>
"""
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
cc = root / "src/freedreno/vulkan/tu_autotune.cc"
hh = root / "src/freedreno/vulkan/tu_autotune.h"


def sub(text, old, new, what):
    n = text.count(old)
    if n != 1:
        sys.exit(f"[autotune_memory] ancora '{what}' encontrada {n} vezes (esperado 1)")
    return text.replace(old, new)


# ---------------------------------------------------------------- header
h = hh.read_text()
h = sub(h,
        "   struct rp_key {\n      uint64_t hash;\n",
        "   struct rp_key {\n      uint64_t hash;\n"
        "      uint64_t stable_hash = 0; /* Sem IOVA: igual entre execucoes (autotune com memoria). */\n",
        "rp_key.hash")
hh.write_text(h)

# ---------------------------------------------------------------- source
c = cc.read_text()

MEMORY_CODE = r'''
/** Autotune com memoria (patch Poco F6 Pro) **/

#include <cerrno>
#include <cstdio>
#include <mutex>
#include <string>
#include <unordered_map>
#include <sys/stat.h>
#include <unistd.h>

#include "util/u_process.h"

namespace {

struct at_memory_state {
   std::mutex mutex;
   bool enabled = false;
   bool dirty = false;
   std::string path;
   uint64_t last_save_ts = 0;
   /* Veredito salvo: 0 = GMEM, 1 = SYSMEM. */
   std::unordered_map<uint64_t, uint8_t> priors;
   /* Votos desta sessao (historicos ja descartados): bit0 = GMEM, bit1 = SYSMEM. */
   std::unordered_map<uint64_t, uint8_t> votes;
};

at_memory_state &
at_mem()
{
   static at_memory_state state;
   return state;
}

bool
at_mem_try_dir(const std::string &dir, std::string &out)
{
   if (dir.empty())
      return false;
   std::string d = dir + "/turnip_autotune";
   mkdir(dir.c_str(), 0755);
   if (mkdir(d.c_str(), 0755) != 0 && errno != EEXIST)
      return false;
   std::string probe = d + "/.probe";
   FILE *f = fopen(probe.c_str(), "w");
   if (!f)
      return false;
   fclose(f);
   unlink(probe.c_str());
   out = d;
   return true;
}

std::string
at_mem_find_dir()
{
   std::string out;
   const char *env;
   if ((env = getenv("TU_AUTOTUNE_CACHE_DIR")) && at_mem_try_dir(env, out))
      return out;
   if ((env = getenv("MESA_SHADER_CACHE_DIR")) && at_mem_try_dir(env, out))
      return out;
   if ((env = getenv("XDG_CACHE_HOME")) && at_mem_try_dir(env, out))
      return out;
   if ((env = getenv("HOME")) && at_mem_try_dir(std::string(env) + "/.cache", out))
      return out;

   /* App Android comum: /data/data/<pacote>/cache */
   FILE *f = fopen("/proc/self/cmdline", "r");
   if (f) {
      char buf[256] = { 0 };
      size_t n = fread(buf, 1, sizeof(buf) - 1, f);
      fclose(f);
      buf[n] = 0;
      std::string pkg(buf);
      size_t colon = pkg.find(':');
      if (colon != std::string::npos)
         pkg = pkg.substr(0, colon);
      if (!pkg.empty() && pkg.find('/') == std::string::npos &&
          at_mem_try_dir("/data/data/" + pkg + "/cache", out))
         return out;
   }
   if ((env = getenv("TMPDIR")) && at_mem_try_dir(env, out))
      return out;
   return std::string();
}

void
at_mem_init()
{
   at_memory_state &m = at_mem();
   std::lock_guard<std::mutex> lock(m.mutex);
   if (m.enabled || !m.path.empty())
      return;

   const char *off = getenv("TU_AUTOTUNE_MEMORY");
   if (off && (off[0] == '0' || off[0] == 'n' || off[0] == 'f'))
      return;

   std::string dir = at_mem_find_dir();
   if (dir.empty()) {
      mesa_logw("autotune-mem: nenhuma pasta gravavel encontrada, memoria desligada");
      return;
   }

   std::string name = util_get_process_name() ? util_get_process_name() : "app";
   for (char &ch : name) {
      if (!((ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z') || (ch >= '0' && ch <= '9') || ch == '.' ||
            ch == '-' || ch == '_'))
         ch = '_';
   }
   m.path = dir + "/" + name + ".tuat";
   m.enabled = true;

   FILE *f = fopen(m.path.c_str(), "r");
   if (f) {
      char header[16] = { 0 };
      if (fscanf(f, "%15s", header) == 1 && std::string(header) == "tuatmem1") {
         unsigned long long key;
         char mode;
         while (fscanf(f, "%llx %c", &key, &mode) == 2) {
            if (mode == 'g' || mode == 's')
               m.priors[(uint64_t) key] = mode == 's' ? 1 : 0;
         }
      }
      fclose(f);
   }
   m.last_save_ts = os_time_get_nano();
   mesa_logi("autotune-mem: %zu render passes lembrados de %s", m.priors.size(), m.path.c_str());
}

/* -1 = sem memoria, 0 = GMEM, 1 = SYSMEM */
int
at_mem_prior(uint64_t stable)
{
   at_memory_state &m = at_mem();
   if (!stable)
      return -1;
   std::lock_guard<std::mutex> lock(m.mutex);
   if (!m.enabled)
      return -1;
   auto it = m.priors.find(stable);
   return it == m.priors.end() ? -1 : it->second;
}

void
at_mem_vote_locked(std::unordered_map<uint64_t, uint8_t> &votes, uint64_t stable, int verdict)
{
   if (!stable || verdict < 0)
      return;
   if (votes.size() > 65536 && votes.find(stable) == votes.end())
      return;
   votes[stable] |= verdict == 1 ? 2 : 1;
}

void
at_mem_vote(uint64_t stable, int verdict)
{
   at_memory_state &m = at_mem();
   std::lock_guard<std::mutex> lock(m.mutex);
   if (!m.enabled)
      return;
   at_mem_vote_locked(m.votes, stable, verdict);
   m.dirty = true;
}

bool
at_mem_should_save(bool force)
{
   at_memory_state &m = at_mem();
   std::lock_guard<std::mutex> lock(m.mutex);
   if (!m.enabled)
      return false;
   if (force)
      return true;
   constexpr uint64_t SAVE_INTERVAL_NS = 30'000'000'000; /* 30s: no Android o jogo costuma ser morto, nao fechado */
   return os_time_get_nano() - m.last_save_ts >= SAVE_INTERVAL_NS;
}

/* live = votos dos historicos ainda vivos. */
void
at_mem_save(const std::unordered_map<uint64_t, uint8_t> &live)
{
   at_memory_state &m = at_mem();
   std::lock_guard<std::mutex> lock(m.mutex);
   if (!m.enabled)
      return;
   m.last_save_ts = os_time_get_nano();

   std::unordered_map<uint64_t, uint8_t> combined = m.votes;
   for (auto &kv : live)
      combined[kv.first] |= kv.second;
   if (combined.empty() && !m.dirty)
      return;

   std::unordered_map<uint64_t, uint8_t> result = m.priors;
   for (auto &kv : combined) {
      if (kv.second == 1)
         result[kv.first] = 0;
      else if (kv.second == 2)
         result[kv.first] = 1;
      else
         result.erase(kv.first); /* render passes parecidos discordam: melhor nao lembrar */
   }

   std::string tmp = m.path + ".tmp";
   FILE *f = fopen(tmp.c_str(), "w");
   if (!f)
      return;
   fprintf(f, "tuatmem1\n");
   for (auto &kv : result)
      fprintf(f, "%016llx %c\n", (unsigned long long) kv.first, kv.second ? 's' : 'g');
   bool ok = fflush(f) == 0;
   fclose(f);
   if (ok && rename(tmp.c_str(), m.path.c_str()) == 0) {
      m.dirty = false;
      at_log_base("autotune-mem: salvo %zu render passes", result.size());
   } else {
      unlink(tmp.c_str());
   }
}

template <typename Histories>
void
at_mem_snapshot_and_save(Histories &histories)
{
   std::unordered_map<uint64_t, uint8_t> live;
   for (auto &kv : histories)
      at_mem_vote_locked(live, kv.first.stable_hash, kv.second.memory_verdict());
   at_mem_save(live);
}

} /* namespace */
'''

# Codigo da memoria logo antes da secao de configuracao.
c = sub(c, "/** Configuration **/\n", MEMORY_CODE + "\n/** Configuration **/\n", "Configuration")

# 1) Chave estavel no construtor do rp_key.
c = sub(c,
        "      std::vector<uint32_t> vec(data_count);\n"
        "      hash = get_hash(vec.data(), vec.size());\n"
        "   }\n}\n",
        "      std::vector<uint32_t> vec(data_count);\n"
        "      hash = get_hash(vec.data(), vec.size());\n"
        "   }\n"
        "\n"
        "   /* Autotune com memoria: mesma ideia, mas sem IOVA (que muda a cada execucao). */\n"
        "   std::vector<uint32_t> stable_data;\n"
        "   stable_data.reserve(4 + pass->attachment_count * 3);\n"
        "   stable_data.push_back(framebuffer->width);\n"
        "   stable_data.push_back(framebuffer->height);\n"
        "   stable_data.push_back(framebuffer->layers);\n"
        "   stable_data.push_back(pass->attachment_count);\n"
        "   for (unsigned i = 0; i < pass->attachment_count; i++) {\n"
        "      const auto &att = pass->attachments[i];\n"
        "      stable_data.push_back((uint32_t) att.format);\n"
        "      stable_data.push_back((uint32_t) att.samples);\n"
        "      stable_data.push_back((att.load ? 1u : 0u) | (att.store ? 2u : 0u) | (att.load_stencil ? 4u : 0u) |\n"
        "                            (att.store_stencil ? 8u : 0u));\n"
        "   }\n"
        "   stable_hash = XXH3_64bits(stable_data.data(), stable_data.size() * sizeof(uint32_t));\n"
        "   if (!stable_hash)\n"
        "      stable_hash = 1;\n"
        "}\n",
        "rp_key ctor end")

c = sub(c,
        "   hash = XXH3_64bits_withSeed(&key.hash, sizeof(key.hash), duplicates);\n",
        "   hash = XXH3_64bits_withSeed(&key.hash, sizeof(key.hash), duplicates);\n"
        "   stable_hash = key.stable_hash ? XXH3_64bits_withSeed(&key.stable_hash, sizeof(key.stable_hash), duplicates) : 0;\n"
        "   if (key.stable_hash && !stable_hash)\n"
        "      stable_hash = 1;\n",
        "rp_key dup ctor")

# 2) Algoritmo profiled: aceitar um "palpite" vindo da memoria.
c = sub(c,
        "      bool is_sysmem_winning = false;\n      uint64_t winning_since_ts = 0;\n\n    public:\n",
        "      bool is_sysmem_winning = false;\n      uint64_t winning_since_ts = 0;\n"
        "      int8_t prior = -1; /* Autotune com memoria: -1 nenhum, 0 GMEM, 1 SYSMEM. */\n\n"
        "    public:\n"
        "      void set_prior(int p)\n"
        "      {\n"
        "         prior = (int8_t) p;\n"
        "         sysmem_probability.store(p == 1 ? 99 : 1, std::memory_order_relaxed);\n"
        "      }\n\n"
        "      bool is_locked() const\n"
        "      {\n"
        "         return locked;\n"
        "      }\n\n"
        "      uint32_t get_probability() const\n"
        "      {\n"
        "         return sysmem_probability.load(std::memory_order_relaxed);\n"
        "      }\n\n",
        "profiled_algo fields")

c = sub(c,
        "               /* Not enough data to make a decision, bias towards least used. */\n"
        "               sysmem_prob = sysmem_ema.count < gmem_ema.count ? PROBABILITY_PREFER_SYSMEM : PROBABILITY_PREFER_GMEM;\n"
        "               should_reset = true;\n",
        "               /* Not enough data to make a decision, bias towards least used. */\n"
        "               if (prior < 0) {\n"
        "                  sysmem_prob = sysmem_ema.count < gmem_ema.count ? PROBABILITY_PREFER_SYSMEM : PROBABILITY_PREFER_GMEM;\n"
        "                  should_reset = true;\n"
        "               }\n"
        "               /* Com memoria: fica no modo lembrado enquanto junta amostras. */\n",
        "profiled warmup")

# 3) Veredito de um historico (para salvar).
c = sub(c,
        "   void process(rp_entry &entry, tu_autotune &at)\n",
        "   /* Autotune com memoria: -1 sem conclusao, 0 GMEM, 1 SYSMEM. */\n"
        "   int memory_verdict() const\n"
        "   {\n"
        "      uint32_t p = profiled.get_probability();\n"
        "      bool evidence = profiled.is_locked() || (sysmem_rp_average.count >= MIN_PROFILE_DURATION_COUNT &&\n"
        "                                                 gmem_rp_average.count >= MIN_PROFILE_DURATION_COUNT);\n"
        "      if (!evidence)\n"
        "         return -1;\n"
        "      if (p <= 1)\n"
        "         return 0;\n"
        "      if (p >= 99)\n"
        "         return 1;\n"
        "      return -1;\n"
        "   }\n\n"
        "   void process(rp_entry &entry, tu_autotune &at)\n",
        "rp_history process")

# 4) Novo historico: aplica a memoria.
c = sub(c,
        "   auto history = rp_histories->emplace(std::make_pair(key, key.hash));\n",
        "   auto history = rp_histories->emplace(std::make_pair(key, key.hash));\n"
        "   {\n"
        "      int prior = at_mem_prior(key.stable_hash);\n"
        "      if (prior >= 0)\n"
        "         history.first->second.profiled.set_prior(prior);\n"
        "   }\n",
        "find_or_create emplace")

# 5) Historico descartado: guarda o voto antes de apagar.
c = sub(c,
        "         at_log_base(\"reaping RP history %016\" PRIx64, history.hash);\n"
        "         rp_histories->erase(*it);\n",
        "         at_log_base(\"reaping RP history %016\" PRIx64, history.hash);\n"
        "         at_mem_vote((*it)->first.stable_hash, history.memory_verdict());\n"
        "         rp_histories->erase(*it);\n",
        "reap erase")

# 6) Salva periodicamente (a cada submit verifica o relogio).
c = sub(c,
        "   reap_old_rp_histories();\n\n   bool has_results = false;\n",
        "   reap_old_rp_histories();\n\n"
        "   if (at_mem_should_save(false)) {\n"
        "      std::shared_lock lock(rp_mutex);\n"
        "      at_mem_snapshot_and_save(*rp_histories);\n"
        "   }\n\n"
        "   bool has_results = false;\n",
        "on_submit reap")

# 7) Carrega ao criar; salva ao destruir.
c = sub(c,
        "   result = VK_SUCCESS;\n   return;\n}\n\ntu_autotune::~tu_autotune()\n{\n",
        "   {\n"
        "      config_t cfg = active_config.load();\n"
        "      if (cfg.is_enabled(algorithm::PROFILED))\n"
        "         at_mem_init();\n"
        "   }\n\n"
        "   result = VK_SUCCESS;\n   return;\n}\n\ntu_autotune::~tu_autotune()\n{\n"
        "   if (at_mem_should_save(true)) {\n"
        "      std::shared_lock lock(rp_mutex);\n"
        "      at_mem_snapshot_and_save(*rp_histories);\n"
        "   }\n\n",
        "ctor/dtor")

# 8) Liga o algoritmo profiled por padrao neste build.
c += r'''

/* Autotune com memoria: usa o algoritmo "profiled" se ninguem escolheu outro. */
__attribute__((constructor)) static void
tu_autotune_memory_default_algo(void)
{
   setenv("TU_AUTOTUNE_ALGO", "profiled", 0);
}
'''

cc.write_text(c)
print("[autotune_memory] patch aplicado")
