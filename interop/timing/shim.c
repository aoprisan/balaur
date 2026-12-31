/* For interop/timing/run.sh only: marks memory as undefined for Valgrind. Valgrind's markers are C macros. */
#include <stddef.h>
#include <stdint.h>
#include <valgrind/memcheck.h>

void balaur_ct_hide(void *p, size_t n) { (void)VALGRIND_MAKE_MEM_UNDEFINED(p, n); }
void balaur_ct_hide64(void *p, size_t n) { (void)VALGRIND_MAKE_MEM_UNDEFINED(p, 8 * n); }
void balaur_ct_show(void *p, size_t n) { (void)VALGRIND_MAKE_MEM_DEFINED(p, n); }
void balaur_ct_show64(void *p, size_t n) { (void)VALGRIND_MAKE_MEM_DEFINED(p, 8 * n); }
uint64_t balaur_ct_show_word(uint64_t v) {
    (void)VALGRIND_MAKE_MEM_DEFINED(&v, sizeof v);
    return v;
}
uint32_t balaur_ct_watched(void) { return (uint32_t)RUNNING_ON_VALGRIND; }
