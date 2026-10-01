module mul2(a0, a1, b0, b1, p0, p1, p2, p3);
  input a0, a1, b0, b1;
  output p0, p1, p2, p3;
  wire t10, t01, t11;
  assign t10 = a1 & b0;
  assign t01 = a0 & b1;
  assign t11 = a1 & b1;
  assign p0 = a0 & b0;
  assign p1 = t10 ^ t01;
  assign p2 = t11 ^ (t10 & t01);
  assign p3 = t11 & (t10 & t01);
endmodule
