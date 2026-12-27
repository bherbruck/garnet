"""Finite sign proof and exact polynomial identities for the CSG integrator."""
from fractions import Fraction as Q
from itertools import product
from math import comb

# A surface sample represents an oriented infinitesimal crossing from
# occupied space to its complement. Four possible Boolean maps of one bit
# exhaust any prefix or suffix after all other memberships are frozen.
maps=list(product((0,1),repeat=2))
def op(k,a,b):
    return (a or b,a and b,a and not b,b and not a)[k]
def sign(which, inside, mode):
    # Coefficient used by cq_sign. 'which' identifies whose patch is
    # crossed, 0 for history and 1 for the newly appended tool.
    if which==0:
        return (1-inside,inside,1-inside,-inside)[mode]
    return (1-inside,inside,-inside,1-inside)[mode]

identities=0
for k,child,other,pre,post in product(range(4),range(2),range(2),maps,maps):
    def occupied(bit):
        a,b=(pre[bit],other) if child==0 else (other,pre[bit])
        return post[op(k,a,b)]
    assert occupied(1)-occupied(0)==(pre[1]-pre[0])*sign(child,other,k)*(post[1]-post[0])
    identities+=1

# A separating projection can certify that a nonlocal tool has
# membership zero on this sheet. Verify erasure and restart in both
# orders, including any remaining suffix as a map of one bit.
for k,bit,post in product(range(4),range(2),maps):
    assert post[op(k,bit,0)]==post[(bit,0,bit,0)[k]]
    assert post[op(k,0,bit)]==post[(bit,0,0,bit)[k]]
    identities+=2

# The two nodes on [0,1] are (1 ± sqrt(1/3))/2. Adding their
# powers cancels every odd radical, leaving an exact rational sum.
for degree in range(4):
    both=sum(Q(comb(degree,j),2**degree*3**(j//2)) for j in range(0,degree+1,2))
    assert both==Q(1,degree+1)

# div(x * product(x_i**alpha_i)) in dimension 3 has coefficient
# 3 + sum(alpha). Check every monomial of degree at most two.
monomials=0
for alpha in product(range(3),repeat=3):
    k=sum(alpha)
    if k<=2:
        assert sum((a+1)*[Q(1,3),Q(1,4),Q(1,5)][k] for a in alpha)==1
        monomials+=1
print(f"{identities} Boolean orientation identities, 4 exact Gauss moments, {monomials} divergence identities")
