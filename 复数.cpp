#pragma once
#include <stdio.h>
#include <math.h>

int is_zero(double x, double eps)
{
    if (fabs(x) <= eps) return 1;
    return 0;
}
int is_eq(double x, double y, double eps)
{
  return is_zero(x-y,eps);
}
struct ComplexTag
{
    double real;
    double imag;
};
typedef struct ComplexTag Complex;

Complex complex_add(const Complex* a, const Complex* b)
{
    Complex c;
    c.real = a->real + b->real;
    c.imag = a->imag + b->imag;
    return c;
}

Complex complex_mul(const Complex* a, const Complex* b)
{
    Complex c;
    c.real = a->real * b->real - a->imag * b->imag;
    c.imag = a->real * b->imag + a->imag * b->real; 
    return c;
}

void complex_print(const Complex* p, double eps)
{
    printf("%.4f", p->real);
    if (fabs(p->imag) > eps)
    {
        printf("%+.4fi", p->imag);
    }
}

int solve_quadratic(double a, double b, double c, Complex* r1, Complex* r2, double eps)
{
    double d = b * b - 4.0 * a * c;
    if (is_zero(d,eps))
    {
        r1->real = -b / (2.0 * a);
        r1->imag = 0.0;
        return 1;
    }
    else if (d > eps)
    {
        r1->imag = 0.0;
        r2->imag = 0.0;
        double sqrt_d = sqrt(d);
        if (a > 0)
        {
            r1->real = (-b - sqrt_d) / (2.0 * a);
            r2->real = (-b + sqrt_d) / (2.0 * a);
        }
        else
        {
            r1->real = (-b + sqrt_d) / (2.0 * a);
            r2->real = (-b - sqrt_d) / (2.0 * a);
        }
        return 2;
    }
    else 
    {
        double real_part = -b / (2.0 * a);
        double imag_part = sqrt(-d) / (2.0 * fabs(a));
        r1->real = real_part;
        r2->real = real_part;
        r1->imag = -imag_part;
        r2->imag = imag_part;
        return -2;
    }
}
