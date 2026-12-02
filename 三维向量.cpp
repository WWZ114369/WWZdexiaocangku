#include<stdlib.h>
#include<math.h>
struct vec3_tag
{
	double v[3];
};
typedef struct vec3_tag vec3;
vec3* vec3_new(void)
{
	vec3* p=(vec3*)malloc(sizeof(vec3));
	p->v[0]=+0.0;
	p->v[1]=+0.0;
	p->v[2]=+0.0;
	return p;
}
void vec3_delete(vec3* p)
{
	free(p);
}
double vec3_x(const vec3* p)
{
	return p->v[0];
}
double vec3_y(const vec3* p)
{
	return p->v[1];
}
double vec3_z(const vec3* p)
{
	return p->v[2];
}
void vec3_set_x(vec3* p, double v)
{
	p->v[0]=v;
}
void vec3_set_y(vec3* p, double v)
{
	p->v[1]=v;
}
void vec3_set_z(vec3* p, double v)
{
	p->v[2]=v;
}
vec3* vec3_let(double x, double y, double z)
{
    vec3* p=(vec3*)malloc(sizeof(vec3));
    p->v[0]=x;
    p->v[1]=y;
    p->v[2]=z;
    return p;
}
double vec3_get(const vec3* p, int i)
{
	return p->v[i];
}
void vec3_set(vec3* p, double x, double y, double z)
{
	p->v[0]=x;
	p->v[1]=y;
	p->v[2]=z;
}
const vec3* vec3_zero(void)
{
	static const vec3 p={{+0.0,+0.0,+0.0}};
	return &p;
}
void vec3_swap(vec3* a, vec3* b)
{
	double x=a->v[0],y=a->v[1],z=a->v[2];
	a->v[0]=b->v[0];
	a->v[1]=b->v[1];
	a->v[2]=b->v[2];
	b->v[0]=x;
	b->v[1]=y;
	b->v[2]=z;
}
vec3* vec3_copy(const vec3* a)
{
	vec3* p=(vec3*)malloc(sizeof(vec3));
	p->v[0]=a->v[0];
	p->v[1]=a->v[1];
	p->v[2]=a->v[2];
	return p;
}
void vec3_assign(vec3* a, const vec3* b)
{
	a->v[0]=b->v[0];
	a->v[1]=b->v[1];
	a->v[2]=b->v[2];
}
int is_zero(double x, double eps)
{
  if(fabs(x)<=eps)
  {
    return 1;
  }
  return 0;
}
int is_eq(double x, double y, double eps)
{
  return is_zero(x-y,eps);
}
void vec3_add(vec3* a, const vec3* b, const vec3* c)
{
  a->v[0] = b->v[0] + c->v[0];
  a->v[1] = b->v[1] + c->v[1];
  a->v[2] = b->v[2] + c->v[2];
}
void vec3_mul(vec3* a, const vec3* b, double c)
{
  a->v[0]=b->v[0]*c;
  a->v[1]=b->v[1]*c;
  a->v[2]=b->v[2]*c;
}
double vec3_dot(const vec3* a, const vec3* b)
{
  return a->v[0]*b->v[0]+a->v[1]*b->v[1]+a->v[2]*b->v[2];
}
void vec3_cross(vec3* a, const vec3* b, const vec3* c)
{
  a->v[0]=b->v[1]*c->v[2]-b->v[2]*c->v[1];
  a->v[1]=b->v[2]*c->v[0]-b->v[0]*c->v[2];
  a->v[2]=b->v[0]*c->v[1]-b->v[1]*c->v[0];
}
double vec3_length(const vec3* a)
{
  return sqrt(vec3_dot(a, a));
}
























