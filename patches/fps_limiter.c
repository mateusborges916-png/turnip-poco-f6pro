/* ---- GPU mais fria: limitador de fps automatico (patch Poco F6 Pro) ---- */
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <time.h>
#include <errno.h>
#include <dlfcn.h>
#include <unistd.h>
#include <sys/syscall.h>

#ifndef FRIA_LOG
#define FRIA_LOG(...) mesa_logi(__VA_ARGS__)
#endif

#define FRIA_WINDOW 60
#define FRIA_NS 1000000000LL

static const int fria_levels[] = { 30, 40, 45, 60, 72, 90, 120 };
#define FRIA_NUM_LEVELS ((int)(sizeof(fria_levels) / sizeof(fria_levels[0])))

static struct {
   pthread_mutex_t lock;
   bool init;
   int fixed_fps;   /* > 0: fixo; 0: automatico; < 0: desligado */
   int max_level;   /* maior degrau permitido no automatico */
   int level;       /* degrau atual */
   int64_t last_exit;
   int64_t work[FRIA_WINDOW];
   int count;       /* amostras na janela */
   int pos;
   int since_change;
   int64_t headroom_since; /* desde quando ha folga para subir (0 = sem folga) */
} fria = { .lock = PTHREAD_MUTEX_INITIALIZER };

static int64_t
fria_now(void)
{
   struct timespec ts;
   clock_gettime(CLOCK_MONOTONIC, &ts);
   return (int64_t)ts.tv_sec * FRIA_NS + ts.tv_nsec;
}

/* ---- Pedido de CPU ao Android (ADPF / Performance Hint API, Android 13+) ----
 * Consoles rodam com clock fixo e alto. Sem root nao da para fixar o clock, mas o Android tem um canal
 * oficial: o app informa quanto tempo levou cada quadro e qual o prazo, e o Android sobe o clock e
 * escolhe o nucleo certo. O driver faz isso pelo jogo, na thread que entrega os quadros.
 * Desligar: TU_ADPF=0 */
typedef void *(*adpf_get_manager_fn)(void);
typedef void *(*adpf_create_fn)(void *, const int32_t *, size_t, int64_t);
typedef int (*adpf_update_fn)(void *, int64_t);
typedef int (*adpf_report_fn)(void *, int64_t);
typedef void (*adpf_close_fn)(void *);

static struct {
   bool tried, ok;
   adpf_get_manager_fn get_manager;
   adpf_create_fn create;
   adpf_update_fn update;
   adpf_report_fn report;
   adpf_close_fn close;
   void *session;
   int32_t tid;
   int64_t target;
} fria_adpf;

static void
fria_adpf_frame(int64_t work, int64_t target)
{
   if (!fria_adpf.tried) {
      fria_adpf.tried = true;
      const char *off = getenv("TU_ADPF");
      if (off && off[0] == '0')
         return;
      void *lib = dlopen("libandroid.so", RTLD_NOW | RTLD_LOCAL);
      if (!lib)
         return;
      fria_adpf.get_manager = (adpf_get_manager_fn) dlsym(lib, "APerformanceHint_getManager");
      fria_adpf.create = (adpf_create_fn) dlsym(lib, "APerformanceHint_createSession");
      fria_adpf.update = (adpf_update_fn) dlsym(lib, "APerformanceHint_updateTargetWorkDuration");
      fria_adpf.report = (adpf_report_fn) dlsym(lib, "APerformanceHint_reportActualWorkDuration");
      fria_adpf.close = (adpf_close_fn) dlsym(lib, "APerformanceHint_closeSession");
      fria_adpf.ok = fria_adpf.get_manager && fria_adpf.create && fria_adpf.update && fria_adpf.report &&
                     fria_adpf.close;
      if (fria_adpf.ok)
         FRIA_LOG("gpu-fria: ADPF disponivel, pedindo CPU ao Android");
   }
   if (!fria_adpf.ok || work <= 0 || target <= 0)
      return;

   int32_t tid = (int32_t) syscall(SYS_gettid);
   if (fria_adpf.session && tid != fria_adpf.tid) {
      fria_adpf.close(fria_adpf.session);
      fria_adpf.session = NULL;
   }
   if (!fria_adpf.session) {
      void *mgr = fria_adpf.get_manager();
      if (!mgr) {
         fria_adpf.ok = false;
         return;
      }
      fria_adpf.session = fria_adpf.create(mgr, &tid, 1, target);
      if (!fria_adpf.session) {
         fria_adpf.ok = false;
         return;
      }
      fria_adpf.tid = tid;
      fria_adpf.target = target;
   }
   if (target != fria_adpf.target) {
      fria_adpf.update(fria_adpf.session, target);
      fria_adpf.target = target;
   }
   fria_adpf.report(fria_adpf.session, work);
}

static void
fria_sleep_until(int64_t t)
{
   struct timespec ts = { .tv_sec = t / FRIA_NS, .tv_nsec = t % FRIA_NS };
   while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, NULL) == EINTR)
      ;
}

static void
fria_init(void)
{
   const char *env = getenv("TU_FPS_LIMIT");
   if (!env || !*env || !strcmp(env, "auto")) {
      fria.fixed_fps = 0;
   } else {
      int v = atoi(env);
      fria.fixed_fps = v > 0 ? v : -1;
   }

   int max_fps = 60;
   const char *max_env = getenv("TU_FPS_LIMIT_MAX");
   if (max_env && atoi(max_env) > 0)
      max_fps = atoi(max_env);
   fria.max_level = 0;
   for (int i = 0; i < FRIA_NUM_LEVELS; i++) {
      if (fria_levels[i] <= max_fps)
         fria.max_level = i;
   }
   fria.level = fria.max_level;
   fria.init = true;

   if (fria.fixed_fps > 0)
      FRIA_LOG("gpu-fria: fps fixo em %d", fria.fixed_fps);
   else if (fria.fixed_fps == 0)
      FRIA_LOG("gpu-fria: fps automatico (teto %d)", fria_levels[fria.max_level]);
}

static int
fria_cmp(const void *a, const void *b)
{
   int64_t x = *(const int64_t *)a, y = *(const int64_t *)b;
   return x < y ? -1 : x > y;
}

/* Percentil 90 do tempo de trabalho por quadro na janela. */
static int64_t
fria_p90(void)
{
   int64_t tmp[FRIA_WINDOW];
   int n = fria.count;
   memcpy(tmp, fria.work, sizeof(int64_t) * n);
   qsort(tmp, n, sizeof(int64_t), fria_cmp);
   return tmp[(n * 9) / 10 < n ? (n * 9) / 10 : n - 1];
}

static void
fria_set_level(int level, const char *why)
{
   if (level == fria.level)
      return;
   FRIA_LOG("gpu-fria: %d -> %d fps (%s)", fria_levels[fria.level], fria_levels[level], why);
   fria.level = level;
   fria.since_change = 0;
   fria.headroom_since = 0;
}

static void
fria_frame_limiter(void)
{
   pthread_mutex_lock(&fria.lock);
   if (!fria.init)
      fria_init();
   int64_t now = fria_now();
   int64_t work = fria.last_exit ? now - fria.last_exit : 0;

   if (fria.fixed_fps < 0) {
      /* Limitador desligado: so pede CPU ao Android, com prazo de 60 fps. */
      if (work > 0 && work <= FRIA_NS / 2)
         fria_adpf_frame(work, FRIA_NS / 60);
      fria.last_exit = now;
      pthread_mutex_unlock(&fria.lock);
      return;
   }

   /* Pausa longa (tela de carregamento, app em segundo plano): recomeca a medicao. */
   if (!fria.last_exit || work > FRIA_NS / 2) {
      fria.count = 0;
      fria.pos = 0;
      fria.since_change = 0;
      fria.headroom_since = 0;
      fria.last_exit = now;
      pthread_mutex_unlock(&fria.lock);
      return;
   }

   int fps;
   if (fria.fixed_fps > 0) {
      fps = fria.fixed_fps;
   } else {
      fria.work[fria.pos] = work;
      fria.pos = (fria.pos + 1) % FRIA_WINDOW;
      if (fria.count < FRIA_WINDOW)
         fria.count++;
      fria.since_change++;

      if (fria.count >= 20 && fria.since_change >= 20) {
         int64_t p90 = fria_p90();
         int64_t cur_interval = FRIA_NS / fria_levels[fria.level];

         if (p90 > cur_interval && fria.level > 0) {
            /* Nao esta dando conta: desce ate o degrau que comporta o p90. */
            int l = fria.level - 1;
            while (l > 0 && p90 > FRIA_NS / fria_levels[l])
               l--;
            fria_set_level(l, "jogo nao mantem o ritmo");
         } else if (fria.level < fria.max_level) {
            int64_t next_interval = FRIA_NS / fria_levels[fria.level + 1];
            if (p90 < next_interval * 85 / 100) {
               if (!fria.headroom_since)
                  fria.headroom_since = now;
               else if (now - fria.headroom_since >= 3 * FRIA_NS) {
                  /* Sobe direto para o maior degrau que cabe com 15% de folga. */
                  int l = fria.level + 1;
                  while (l < fria.max_level && p90 < (FRIA_NS / fria_levels[l + 1]) * 85 / 100)
                     l++;
                  fria_set_level(l, "sobrou folga por 3 s");
               }
            } else {
               fria.headroom_since = 0;
            }
         }
      }
      fps = fria_levels[fria.level];
   }

   /* Prazo pedido ao Android: o do proximo degrau, para a CPU ter folga para subir o fps.
    * No teto (ou fps fixo), o prazo do proprio degrau. */
   {
      int64_t adpf_target = FRIA_NS / fps;
      if (fria.fixed_fps == 0 && fria.level < fria.max_level)
         adpf_target = FRIA_NS / fria_levels[fria.level + 1];
      fria_adpf_frame(work, adpf_target);
   }

   int64_t target = fria.last_exit + FRIA_NS / fps;
   pthread_mutex_unlock(&fria.lock);

   if (now < target)
      fria_sleep_until(target);

   pthread_mutex_lock(&fria.lock);
   int64_t after = fria_now();
   /* Mantem o ritmo sem acumular atraso. */
   fria.last_exit = (after - target < FRIA_NS / fps / 4 && now < target) ? target : after;
   pthread_mutex_unlock(&fria.lock);
}
/* ---- fim do limitador ---- */
