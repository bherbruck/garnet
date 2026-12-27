# A convex field for order-two corner sections

Use the normalized support-plane profile
\[
x(t)=\alpha(t),\quad y(t)=\alpha(1-t),\quad
\alpha(t)=\frac{w(1-t)^4}{((1-t)^3+t^3)(t+w(1-t))}.
\]
For the equal-area section, \(w \approx 1.525212404587047\). Here \(w\) is one minus the thumbweight.

## Exact trace and regularity

Write \(v=\sqrt{x'^2+y'^2}\), \(D=-x'y'/v\), \(N=\int_0^1 D\,dt\). Define the one-dimensional field by
\[
F(x(t))=\frac1N\int_0^t D(\tau)\,d\tau.
\]
The first coordinate decreases from 1 to 0. The density is symmetric under \(t\mapsto1-t\), so \(F(x)+F(y)=1\) on the required section. Differentiating gives
\[
F'(x)=-\frac{y'}{Nv}, \qquad
F''(x)=\frac{y'x''-x'y''}{Nv^3}.
\]
The second derivative equals the signed section curvature divided by \(N\).

For \(k=t/(1-t)\), write \(X=w/((1+k^3)(w+k))\) and \(Y=X(1/k)\).
Direct differentiation with respect to \(k\) gives
\[
Y'X''-X'Y''=
\frac{2k^2 w^2\left[6w(k^4+1)+(8w^2-6w+10)(k^3+k)
 +(3w^3-2w^2+21w-10)k^2\right]}
{(k+1)^2(k+w)^3(kw+1)^3(k^2-k+1)^3}.
\]
All polynomial coefficients in the numerator are nonnegative for \(w\ge 1\). The profile has nonzero speed in \(t\) at both endpoints, with curvature tending to zero. Consequently \(F\) is decreasing and convex on the closed interval, with \(F''(0)=F''(1)=0\), \(F'(0)=-1/N\), and \(F'(1)=0\). The extensions \(F(x)=1-x/N\) below zero and \(F(x)=0\) above one are twice continuously differentiable.

For comparison, the former fourth-power odds \(F_{\rm old}(X)=k^4/(1+k^4)\) satisfy the trace identity, but \(F_{\rm old}(x)=1-x/w-w^{-1/4}x^{5/4}+O(x^{3/2})\) as \(x\to0^+\). Its second derivative is negative and unbounded there.

## A symmetric setback

Use normalized coordinates \(X_i\) measured inward in units of radius. Set \(s=\mathrm{setback}/\mathrm{radius}\), \(m=\alpha(1/2)\), \(A=s+2m\). For positive \(c\) and integer \(p\ge3\), the field used here with \(c=2, p=4\) is
\[
G=\sum_i F(X_i) + c\left(1-\frac{\sum_i X_i}{A}\right)_+^p .
\]
The solid is the sublevel \(G\le1\) intersected with the opposite stock bounds. Every summand is convex and twice continuously differentiable. Wherever \(G=1\), a positive contribution gives a strictly negative coordinate derivative, hence the level surface is regular. Permuting axes leaves it unchanged. Convexity rules out concave reversals of its principal curvatures. On an edge section at station \(s\), \(F(X)+F(Y)=1\) implies \(F((X+Y)/2)\le1/2\) by convexity, so \(X+Y\ge2m\). The additive term and its first two derivatives therefore vanish all along the prescribed section and beyond. At \((0,1,1)\), the added term forces additional flat retreat whenever \(A>2\). Shorter setbacks need separate handling to guarantee this last property.

## Numerical implementation

The equal-area implementation approximates \(F(x(t))/t^4\) by a Chebyshev interpolant on \(0\le t\le1/2\). Its 36 values are computed with 64-point Gaussian quadrature. The other half uses symmetry. This factors out the fourth-order endpoint behavior and avoids quadrature per query. The derivative and normal use the profile derivatives directly. The regularity proof applies to the exact field. The finite-precision implementation is checked numerically.

