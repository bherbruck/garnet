#ifndef GARNET_PARTS_CONTOUR_H
#define GARNET_PARTS_CONTOUR_H

// Each row is [ax, ay, bx, by]. The polygon closes back to row zero.
// Keep the rows unchanged between prepareContour and the last query.
// Like transition_distance, this returns planar signed distance to the
// interpolated chords. It does not measure distance along a loft normal.
typedef struct {
    float x0, y0, x1, y1;
} GcBox;

typedef struct {
    GcBox a, b;
} GcBounds;

typedef struct {
    const float *rows;
    int n;
    GcBounds tree[256]; // root 1, at most 128 leaves of eight edges
} GcRing;

static GcRing gcRings[256];

static void gcExtend(GcBox *b, float x, float y) {
    if (x < b->x0) b->x0 = x;
    if (x > b->x1) b->x1 = x;
    if (y < b->y0) b->y0 = y;
    if (y > b->y1) b->y1 = y;
}

static void gcBuild(GcRing *ring, int node, int first, int end) {
    GcBounds *box = &ring->tree[node];
    if (end - first <= 8) {
        const float *p = ring->rows + 4 * first;
        box->a = (GcBox){p[0], p[1], p[0], p[1]};
        box->b = (GcBox){p[2], p[3], p[2], p[3]};
        for (int i = first + 1; i <= end; ++i) {
            p = ring->rows + (i == ring->n ? 0 : 4 * i);
            gcExtend(&box->a, p[0], p[1]);
            gcExtend(&box->b, p[2], p[3]);
        }
    } else {
        int mid = (first + end) >> 1;
        gcBuild(ring, node * 2, first, mid);
        gcBuild(ring, node * 2 + 1, mid, end);
        *box = ring->tree[node * 2];
        const GcBounds *right = &ring->tree[node * 2 + 1];
        gcExtend(&box->a, right->a.x0, right->a.y0);
        gcExtend(&box->a, right->a.x1, right->a.y1);
        gcExtend(&box->b, right->b.x0, right->b.y0);
        gcExtend(&box->b, right->b.x1, right->b.y1);
    }
}

static void prepareContour(int id, const float *xy, int n) {
    if ((unsigned)id >= 256) return;
    GcRing *ring = &gcRings[id];
    ring->rows = xy;
    ring->n = xy && n >= 3 && n <= 1024 ? n : 0;
    if (ring->n) gcBuild(ring, 1, 0, n);
}

typedef struct {
    int node, first, end, right;
    float d2;
} GcVisit;

// Nonnegative weights keep each interpolated point inside its interpolated
// endpoint bounds. Use identical arithmetic for the bounds and vertices.
static inline GcVisit gcVisit(const GcRing *ring, int node, int first, int end,
                               float x, float y, float r, float s) {
    const GcBounds *box = &ring->tree[node];
    float x0 = r * box->a.x0 + s * box->b.x0;
    float y0 = r * box->a.y0 + s * box->b.y0;
    float x1 = r * box->a.x1 + s * box->b.x1;
    float y1 = r * box->a.y1 + s * box->b.y1;
    float dx = x < x0 ? x0 - x : x > x1 ? x - x1 : 0;
    float dy = y < y0 ? y0 - y : y > y1 ? y - y1 : 0;
    return (GcVisit){node, first, end, (x < x0) & (y >= y0) & (y < y1),
                     dx * dx + dy * dy};
}

static float contour(int id, const float *xy, int n, float x, float y, float s) {
    if (!xy || n < 3) return 1e30f;
    const GcRing *ring = (unsigned)id < 256 ? &gcRings[id] : 0;
    int indexed = ring && n == ring->n && ring->rows == xy;
    float r = 1.0f - s, best = __builtin_inff();
    int inside = 0, count = 0;
    GcVisit stack[7], q = {1, 0, n, 0, 0};
    for (;;) {
        if (q.d2 > best) {
            // Crossing parity telescopes to the endpoint classifications
            // for a chain entirely to the right of this point.
            if (q.right) {
                const float *a = xy + 4 * q.first;
                const float *b = xy + (q.end == n ? 0 : 4 * q.end);
                inside ^= (r*a[1] + s*a[3] > y) != (r*b[1] + s*b[3] > y);
            }
        } else if (indexed && q.end - q.first > 8) {
            int mid = (q.first + q.end) >> 1;
            GcVisit a = gcVisit(ring, 2*q.node, q.first, mid, x, y, r, s);
            GcVisit b = gcVisit(ring, 2*q.node + 1, mid, q.end, x, y, r, s);
            if (a.d2 <= b.d2) {
                stack[count++] = b;
                q = a;
            } else {
                stack[count++] = a;
                q = b;
            }
            continue;
        } else {
            const float *p = xy + 4 * q.first;
            float ax = r*p[0] + s*p[2], ay = r*p[1] + s*p[3];
            for (int i = q.first + 1; i <= q.end; ++i) {
                p = xy + (i == n ? 0 : 4 * i);
                float bx = r*p[0] + s*p[2], by = r*p[1] + s*p[3];
                float ex = bx - ax, ey = by - ay;
                float u = x - ax, v = y - ay;
                if ((ay > y) != (by > y))
                    inside ^= (u*ey < v*ex) == (ey > 0);
                float along = u*ex + v*ey, len2 = ex*ex + ey*ey;
                if (along >= len2) {
                    u = x - bx;
                    v = y - by;
                } else if (along > 0) {
                    float t = along / len2;
                    u -= t*ex;
                    v -= t*ey;
                }
                float d2 = u*u + v*v;
                if (d2 < best) best = d2;
                ax = bx;
                ay = by;
            }
        }
        if (!count) break;
        q = stack[--count];
    }
    float d = __builtin_sqrtf(best);
    return inside ? -d : d;
}

#endif
